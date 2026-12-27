"""The Greenhouse and Lever adapters against response shapes recorded on 2026-12-27,
trimmed to the fields they read."""

from __future__ import annotations

from typing import Any

import pytest

from sources import greenhouse, lever
from sources.base import Filters, Harvest

INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
PUNE = INDIA.model_copy(update={"locations": ["Pune"]})
BENGALURU_OFFICE = {"name": "Bengaluru", "location": "Bengaluru, Karnataka, India"}


class FakeFetcher:
    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.urls: list[str] = []

    async def get_json(self, url: str) -> Any:
        self.urls.append(url)
        return self.answer


async def nothing_stored(url: str) -> bool:
    return False


@pytest.fixture(autouse=True)
def no_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lever, "CRAWL_DELAY", 0)


def gh(title: str = "AI Engineer", place: str = "Bengaluru", **overrides: Any) -> dict[str, Any]:
    return {
        "id": 4001,
        "title": title,
        "location": {"name": place},
        "offices": [BENGALURU_OFFICE],
        "first_published": "2026-12-18T14:50:07-05:00",
        "absolute_url": f"https://job-boards.greenhouse.io/acme/jobs/{title}",
        "content": "&lt;p&gt;Build with &lt;b&gt;Lang&lt;/b&gt;Chain &amp;amp; Python.&lt;/p&gt;",
        **overrides,
    }


def lv(title: str = "AI Engineer", **overrides: Any) -> dict[str, Any]:
    return {
        "id": "71edf131",
        "text": title,
        "country": "IN",
        "workplaceType": "onsite",
        "categories": {
            "location": "Noida, Uttar Pradesh",
            "allLocations": ["Noida, Uttar Pradesh"],
            "commitment": "Full-time Employment",
        },
        "createdAt": 1787356944601,
        "hostedUrl": f"https://jobs.lever.co/acme/{title}",
        "description": "<div>About us</div>",
        "lists": [{"text": "Skills & tools", "content": "<li>Python</li>"}],
        "additional": "<div>Benefits</div>",
        **overrides,
    }


async def pull_gh(*jobs: dict[str, Any], filters: Filters = INDIA, **kwargs: Any) -> Harvest:
    source = {"name": "Acme", "config": {"board": "acme"}}
    stored = kwargs.pop("is_stored", nothing_stored)
    http: Any = FakeFetcher({"jobs": list(jobs)})
    return await greenhouse.fetch(source, http, stored, filters, **kwargs)


async def pull_lv(*jobs: dict[str, Any], filters: Filters = INDIA) -> Harvest:
    source = {"name": "Acme", "config": {"board": "acme"}}
    http: Any = FakeFetcher(list(jobs))
    return await lever.fetch(source, http, nothing_stored, filters)


async def test_greenhouse_maps_a_posting() -> None:
    [posting] = (await pull_gh(gh())).postings
    assert (posting.refId, posting.company, posting.country) == ("4001", "Acme", "India")
    assert posting.location == "Bengaluru, India"
    assert posting.html == "<p>Build with <b>Lang</b>Chain &amp; Python.</p>"
    assert posting.postedAt is not None and posting.postedAt.year == 2026


@pytest.mark.parametrize(
    ("place", "offices", "location"),
    [
        # Zscaler's spelling, office included.
        ("Bangalore, IND", [{"name": "x", "location": "Bangalore, IND"}], "Bangalore, India"),
        ("Bangalore, IND; Pune, IND", [], "Bangalore, India; Pune, India"),
        ("Remote", [{"name": "India", "location": None}], "Remote, India"),
        ("Remote - India", [], "Remote - India"),
    ],
)
async def test_greenhouse_finds_india_however_it_is_written(
    place: str, offices: list[dict[str, Any]], location: str
) -> None:
    [posting] = (await pull_gh(gh(place=place, offices=offices))).postings
    assert posting.location == location


@pytest.mark.parametrize(
    ("place", "offices"),
    [
        # An India office beside another one does not put a Dublin job in India.
        ("Dublin", [BENGALURU_OFFICE, {"name": "Dublin", "location": "Dublin, Ireland"}]),
        ("Indianapolis, IN", []),
        ("Austin, TX", [{"name": "Austin", "location": "Austin, Texas, United States"}]),
    ],
)
async def test_greenhouse_leaves_other_countries_out(
    place: str, offices: list[dict[str, Any]]
) -> None:
    assert (await pull_gh(gh(place=place, offices=offices))).postings == []


async def test_a_picked_city_does_not_keep_another_city_in_its_country() -> None:
    assert (await pull_gh(gh(), filters=PUNE)).postings == []
    assert (await pull_lv(lv(), filters=PUNE)).postings == []


async def test_lever_maps_a_posting() -> None:
    [posting] = (await pull_lv(lv())).postings
    assert posting.location == "Noida, Uttar Pradesh, India"
    assert (posting.country, posting.jobType, posting.workMode) == ("India", "full_time", "on_site")
    # The requirements live in `lists`; losing them would leave nothing to score.
    assert posting.html == (
        "<div>About us</div><h3>Skills &amp; tools</h3><ul><li>Python</li></ul><div>Benefits</div>"
    )


async def test_titles_come_before_skills_and_other_titles_are_reported() -> None:
    filters = INDIA.model_copy(update={"skills": ["Python"]})
    harvest = await pull_gh(
        gh("Backend Engineer"),
        gh("AI Engineer"),
        gh("Recruiter", content="Hiring"),
        filters=filters,
    )
    assert [p.title for p in harvest.postings] == ["AI Engineer", "Backend Engineer"]
    assert (harvest.fetched, harvest.bySkill) == (3, 1)
    assert harvest.otherTitles == ["Backend Engineer", "Recruiter"]


async def test_a_stored_posting_is_known_and_the_limit_counts_only_new_ones() -> None:
    async def first_is_stored(url: str) -> bool:
        return url.endswith("AI One")

    harvest = await pull_gh(
        gh("AI One"), gh("AI Two"), gh("AI Three"), is_stored=first_is_stored, limit=1
    )
    assert harvest.known == 1
    assert [p.title for p in harvest.postings] == ["AI Two"]


async def test_a_malformed_posting_costs_only_itself() -> None:
    harvest = await pull_gh({"id": 1}, gh(location=None), gh())
    assert (harvest.failed, len(harvest.postings)) == (2, 1)
