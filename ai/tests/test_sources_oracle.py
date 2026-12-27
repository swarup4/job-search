"""The Oracle adapter against response shapes recorded on 2026-12-27, trimmed to the
fields it reads."""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

import httpx
import pytest

from sources import oracle
from sources.base import Filters, Harvest
from sources.http import RobotsDisallowed
from sources.run import run_source

INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
SOURCE = {
    "name": "Acme",
    "platform": "oracle",
    "config": {"host": "acme.fa.oraclecloud.com", "site": "CX_1"},
}
FACET = [{"Id": 11, "Name": "United States"}, {"Id": 22, "Name": "India"}]


def row(job_id: str, title: str = "AI Engineer", **overrides: Any) -> dict[str, Any]:
    return {
        "Id": job_id,
        "Title": title,
        "PrimaryLocation": "Pune, MH, India",
        "PrimaryLocationCountry": "IN",
        "secondaryLocations": [],
        **overrides,
    }


def detail(**overrides: Any) -> dict[str, Any]:
    return {
        "ExternalPostedStartDate": "2026-12-24T10:31:50+00:00",
        "ExternalDescriptionStr": "<p>Build agents.</p>",
        "ExternalResponsibilitiesStr": "",
        "ExternalQualificationsStr": "<ul><li><b>LangChain</b> and Python</li></ul>",
        "CorporateDescriptionStr": "<p>Acme uses Kubernetes everywhere.</p>",
        "JobSchedule": "Full time",
        "WorkplaceType": "Hybrid",
        **overrides,
    }


class FakeOracle:
    """Answers a search from `rows` (or `by_keyword`), honouring limit and offset."""

    def __init__(
        self,
        rows: list[dict[str, Any]],
        details: dict[str, Any] | None = None,
        by_keyword: dict[str, list[dict[str, Any]]] | None = None,
        facet: list[dict[str, Any]] | None = None,
        allow: bool = True,
    ) -> None:
        self.rows = rows
        self.details = details or {}
        self.by_keyword = by_keyword or {}
        self.facet = FACET if facet is None else facet
        self.allow = allow
        self.searches: list[dict[str, str]] = []
        self.detailed: list[str] = []

    async def allowed(self, url: str) -> bool:
        return self.allow

    async def get_json(self, url: str) -> Any:
        finder = url.partition("finder=")[2]
        if finder.startswith("ById"):
            job_id = finder.split('"')[1]
            self.detailed.append(job_id)
            answer = self.details.get(job_id, detail())
            if isinstance(answer, Exception):
                raise answer
            return {"items": [answer] if answer else []}
        terms = dict(term.split("=", 1) for term in finder.partition(";")[2].split(","))
        self.searches.append(terms)
        rows = self.by_keyword.get(unquote(terms["keyword"])) if "keyword" in terms else self.rows
        rows = rows or []
        start, size = int(terms.get("offset", 0)), int(terms["limit"])
        found = {"TotalJobsCount": len(rows), "requisitionList": rows[start : start + size]}
        return {"items": [{**found, "locationsFacet": self.facet}]}


async def nothing_stored(url: str) -> bool:
    return False


async def pull(http: Any, filters: Filters = INDIA, **kwargs: Any) -> Harvest:
    return await oracle.fetch(
        SOURCE, http, kwargs.pop("is_stored", nothing_stored), filters, **kwargs
    )


async def test_a_posting_is_read_from_its_row_and_detail() -> None:
    other = {"Name": "Bengaluru, Karnataka, India", "CountryCode": "IN"}
    harvest = await pull(FakeOracle([row("7", secondaryLocations=[other])]))

    [posting] = harvest.postings
    assert posting.refId == "7"
    assert posting.location == "Pune, MH, India; Bengaluru, Karnataka, India"
    assert (posting.country, posting.jobType, posting.workMode) == ("India", "full_time", "hybrid")
    assert posting.postedAt is not None and posting.postedAt.day == 24
    assert posting.listingUrl == (
        "https://acme.fa.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/7"
    )
    assert "Build agents" in posting.html and "Python" in posting.html
    assert "Kubernetes" not in posting.html


async def test_every_page_is_read_and_only_wanted_rows_cost_a_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(oracle, "PAGE_SIZE", 2)
    abroad = row("4", PrimaryLocation="Austin, TX, United States", PrimaryLocationCountry="US")
    http = FakeOracle([row("1"), row("2", "Accountant"), row("3"), abroad, row("5")])
    harvest = await pull(http)

    assert harvest.fetched == 5
    assert sorted(http.detailed) == ["1", "3", "5"]
    assert harvest.otherTitles == ["Accountant"]


async def test_the_list_is_narrowed_only_when_every_wanted_country_is_in_the_facet() -> None:
    http = FakeOracle([row("1")])
    await pull(http)
    assert http.searches[-1]["selectedLocationsFacet"] == "22"

    http = FakeOracle([row("1")])
    await pull(http, INDIA.model_copy(update={"countries": ["India", "Singapore"]}))
    assert "selectedLocationsFacet" not in http.searches[-1]


async def test_a_skill_result_counts_only_when_its_description_names_the_skill() -> None:
    http = FakeOracle(
        [row("1")],
        details={"9": detail(ExternalQualificationsStr="<p>Excel</p>")},
        by_keyword={'"LangChain"': [row("1"), row("8", "Developer"), row("9", "Analyst")]},
    )
    harvest = await pull(http, INDIA.model_copy(update={"skills": ["LangChain"]}))

    assert [posting.refId for posting in harvest.postings] == ["1", "8"]
    assert harvest.bySkill == 1
    assert sorted(http.detailed) == ["1", "8", "9"]


async def test_a_skill_cannot_break_out_of_the_search_term() -> None:
    http = FakeOracle([])
    await pull(http, INDIA.model_copy(update={"skills": ['C++, "x";siteNumber=CX_9']}))
    assert unquote(http.searches[-1]["keyword"]) == '"C++, x;siteNumber=CX_9"'
    assert "%2C" in http.searches[-1]["keyword"]


async def test_a_stored_posting_is_not_fetched_and_the_limit_holds() -> None:
    async def first_is_stored(url: str) -> bool:
        return url.endswith("/job/1")

    http = FakeOracle([row("1"), row("2"), row("3")])
    harvest = await pull(http, is_stored=first_is_stored, limit=1)
    assert harvest.known == 1
    assert http.detailed == ["2"]


async def test_a_bad_detail_costs_only_that_posting() -> None:
    empty = detail(ExternalDescriptionStr="", ExternalQualificationsStr="<p> </p>")
    http = FakeOracle(
        [row("1"), row("2"), row("3"), row("4")],
        details={"1": None, "2": httpx.ReadTimeout("slow"), "3": empty},
    )
    harvest = await pull(http)
    assert [posting.refId for posting in harvest.postings] == ["4"]
    assert harvest.failed == 3


async def test_a_posting_with_only_a_summary_uses_it() -> None:
    summary = detail(
        ExternalDescriptionStr=None,
        ExternalQualificationsStr=None,
        ShortDescriptionStr="Support customers.",
    )
    [posting] = (await pull(FakeOracle([row("1")], details={"1": summary}))).postings
    assert posting.html == "Support customers."


async def test_a_label_oracle_renamed_is_not_guessed_at() -> None:
    http = FakeOracle([row("1")], details={"1": detail(WorkplaceType="Field", JobSchedule=None)})
    [posting] = (await pull(http)).postings
    assert (posting.workMode, posting.jobType) == (None, None)


async def test_a_disallowed_careers_page_stops_the_company() -> None:
    with pytest.raises(RobotsDisallowed):
        await pull(FakeOracle([row("1")], allow=False))


async def test_an_empty_answer_is_that_companys_error_not_the_runs() -> None:
    class Empty(FakeOracle):
        async def get_json(self, url: str) -> Any:
            return {"items": []}

    http: Any = Empty([])
    result = await run_source(SOURCE, http, INDIA)
    assert result["error"].startswith("IndexError")
