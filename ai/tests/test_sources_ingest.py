"""The one write path every adapter shares, the filters in front of it, and the run
that reports on both."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_servers.jobpilot_api.client import JobPilotApiError
from sources import base, run
from sources.base import Filters, Harvest, Posting, dedup_hash, ingest
from sources.expiry import Sweep
from sources.http import RobotsDisallowed

FILTERS = Filters(titles=["LLM"], locations=["India"], workdayMaxPages=5)

POSTING = Posting(
    refId="R00334988",
    title="Senior LLM Engineer",
    company="Accenture",
    location="Bengaluru, India",
    jobType="full_time",
    listingUrl="https://accenture.wd103.myworkdayjobs.com/AccentureCareers/job/Bengaluru/x",
    html="<p><b>Role:</b> build RAG pipelines</p><ul><li>Python</li></ul>",
)


class FakeClient:
    def __init__(
        self,
        job_duplicate: bool = False,
        has_description: bool = False,
        fail_with: int | None = None,
    ) -> None:
        self.job_duplicate = job_duplicate
        self.has_description = has_description
        self.fail_with = fail_with
        self.jobs: list[dict[str, Any]] = []
        self.descriptions: list[dict[str, Any]] = []
        self.linked: list[tuple[str, str]] = []
        # The stored description with the same text, and the job it belongs to.
        self.description_duplicate = False
        self.description_owner: str | None = None

    async def create_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        if self.fail_with:
            raise JobPilotApiError(self.fail_with, "refused")
        self.jobs.append(payload)
        return {"id": "j1", "duplicate": self.job_duplicate}

    async def get_description_for_job(self, job_id: str) -> dict[str, Any] | None:
        return {"id": "d0"} if self.has_description else None

    async def create_description(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.descriptions.append(payload)
        return {"id": "d1", "duplicate": self.description_duplicate}

    async def get_description(self, description_id: str) -> dict[str, Any]:
        return {"id": description_id, "jobId": self.description_owner}

    async def link_description(self, description_id: str, job_id: str) -> dict[str, Any]:
        self.linked.append((description_id, job_id))
        return {}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    client = FakeClient()
    monkeypatch.setattr(base, "client", client)
    return client


async def test_a_new_posting_writes_job_description_and_link(fake: FakeClient) -> None:
    assert await ingest(POSTING) is True

    job = fake.jobs[0]
    assert job["source"] == "career_page"
    assert job["refId"] == "R00334988"
    assert job["dedupHash"] == dedup_hash(POSTING)

    description = fake.descriptions[0]
    assert description["region"] == "feed"
    assert "**Role:** build RAG pipelines" in description["markdown"]
    assert "<p>" not in description["markdown"]
    assert description["links"] == [POSTING.listingUrl]
    assert fake.linked == [("d1", "j1")]


async def test_the_boards_country_is_sent_with_the_job(fake: FakeClient) -> None:
    """The server parses `location` only when the board gave no country of its own."""
    await ingest(POSTING.model_copy(update={"country": "India"}))
    await ingest(POSTING)

    assert [job["country"] for job in fake.jobs] == ["India", None]


async def test_a_stored_posting_is_left_alone(fake: FakeClient) -> None:
    fake.job_duplicate = fake.has_description = True
    assert await ingest(POSTING) is False
    assert fake.descriptions == []


async def test_a_stored_posting_missing_its_description_is_repaired(fake: FakeClient) -> None:
    fake.job_duplicate = True
    assert await ingest(POSTING) is False
    assert fake.linked == [("d1", "j1")]


async def test_a_description_stored_before_a_run_died_is_still_linked(fake: FakeClient) -> None:
    fake.job_duplicate = fake.description_duplicate = True
    assert await ingest(POSTING) is False
    assert fake.linked == [("d1", "j1")]


async def test_text_another_job_already_holds_stays_with_that_job(fake: FakeClient) -> None:
    fake.description_duplicate = True
    fake.description_owner = "j0"
    assert await ingest(POSTING) is True
    assert fake.linked == []


def test_the_same_req_id_at_two_companies_is_two_jobs() -> None:
    other = POSTING.model_copy(update={"company": "Genpact"})
    assert dedup_hash(POSTING) != dedup_hash(other)


def test_titles_are_matched_on_word_boundaries() -> None:
    filters = Filters(titles=["AI", "Machine Learning"], locations=["India"], workdayMaxPages=5)
    assert filters.title_wanted("AI / ML Engineer")
    assert filters.title_wanted("Lead ai Architect")
    assert filters.title_wanted("Machine Learning Scientist")
    assert not filters.title_wanted("Maintenance Lead")
    assert not filters.title_wanted("Email Marketing Specialist")


def test_locations_are_matched_on_word_boundaries() -> None:
    filters = Filters(titles=["AI"], locations=["India"], workdayMaxPages=5)
    assert filters.location_wanted("Bengaluru, Karnataka, India")
    assert filters.location_wanted("Remote", "india")
    assert not filters.location_wanted("Indianapolis, IN")


def test_a_picked_city_keeps_its_country_but_only_its_postings() -> None:
    """What the server sends for "Bengaluru, IN": India for the board's country facet,
    and the city under each spelling for the posting itself."""
    filters = Filters.from_preferences(
        {
            "locations": ["Bengaluru, IN"],
            "locationCountries": ["India"],
            "locationTerms": ["Bengaluru", "bengaluru", "bangalore"],
        }
    )
    assert filters.country_wanted("India")
    assert filters.location_wanted("India", "Bangalore, Karnataka")
    assert not filters.location_wanted("India", "Pune, Maharashtra")


def adapter_returning(harvest: Harvest):
    async def fetch(
        source: dict[str, Any], http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        return harvest

    return fetch


async def test_a_run_counts_new_duplicate_and_failed(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    monkeypatch.setitem(
        run.ADAPTERS,
        "workday",
        adapter_returning(Harvest(fetched=40, failed=1, postings=[POSTING])),
    )
    result = await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]
    assert result == {
        "fetched": 40, "matched": 1, "new": 1, "duplicate": 0, "failed": 1, "bySkill": 0,
    }  # fmt: skip


async def test_postings_skipped_as_stored_count_as_duplicates(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    monkeypatch.setitem(
        run.ADAPTERS, "workday", adapter_returning(Harvest(fetched=60, known=9, postings=[POSTING]))
    )
    result = await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]
    assert result == {
        "fetched": 60, "matched": 10, "new": 1, "duplicate": 9, "failed": 0, "bySkill": 0,
    }  # fmt: skip


@pytest.mark.parametrize("unread", [False, True])
async def test_a_robots_refusal_and_an_unread_file_are_told_apart(
    monkeypatch: pytest.MonkeyPatch, unread: bool
) -> None:
    class Refusing:
        def robots_unread(self, url: str) -> bool:
            return unread

    async def refuse(
        source: dict[str, Any], http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        raise RobotsDisallowed("https://zoom.wd5.myworkdayjobs.com/Zoom/")

    monkeypatch.setitem(run.ADAPTERS, "workday", refuse)
    http: Any = Refusing()
    result = await run.run_source({"platform": "workday"}, http, FILTERS)
    assert result.get("blocked", False) is not unread
    assert result["error"]
    assert result["new"] == 0


async def test_a_missing_token_stops_the_run(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    fake.fail_with = 401
    monkeypatch.setitem(run.ADAPTERS, "workday", adapter_returning(Harvest(postings=[POSTING])))
    with pytest.raises(JobPilotApiError):
        await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]


async def test_a_refused_write_is_counted_and_the_run_goes_on(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    fake.fail_with = 422
    monkeypatch.setitem(
        run.ADAPTERS, "workday", adapter_returning(Harvest(postings=[POSTING, POSTING]))
    )
    result = await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]
    assert result["failed"] == 2
    assert "refused" in result["error"]


def test_unsaved_or_empty_preferences_fall_back_to_the_defaults() -> None:
    assert Filters.from_preferences(None).titles == base.DEFAULT_TITLES
    partial = Filters.from_preferences({"roles": ["LLM"], "locations": []})
    assert partial.titles == ["LLM"]
    assert partial.locations == base.DEFAULT_LOCATIONS
    assert partial.workdayMaxPages == base.DEFAULT_WORKDAY_MAX_PAGES


# --- a run limited to N new jobs ----------------------------------------------


def posting(ref: str) -> Posting:
    return POSTING.model_copy(update={"refId": ref})


async def test_a_limited_run_stores_no_more_than_its_limit(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    monkeypatch.setitem(
        run.ADAPTERS, "workday", adapter_returning(Harvest(postings=[posting("R1"), posting("R2")]))
    )
    budget = run.Budget(1)

    result = await run.run_source({"platform": "workday"}, None, FILTERS, budget)  # type: ignore[arg-type]

    assert result["new"] == 1
    assert len(fake.jobs) == 1
    assert budget.spent


async def test_a_company_reached_after_the_limit_is_skipped(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    seen: list[Any] = []

    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        seen.append(limit)
        return Harvest(postings=[posting("R1")])

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)

    result = await run.run_source({"platform": "workday"}, None, FILTERS, run.Budget(0))  # type: ignore[arg-type]

    assert result["skipped"] is True
    assert seen == [] and fake.jobs == []


async def test_the_adapter_is_told_how_many_the_run_can_still_take(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    seen: list[Any] = []

    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        seen.append(limit)
        return Harvest()

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)
    await run.run_source({"platform": "workday"}, None, FILTERS, run.Budget(7))  # type: ignore[arg-type]
    await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]

    assert seen == [7, None]


async def test_a_skipped_company_keeps_its_last_real_result(
    monkeypatch: pytest.MonkeyPatch, fake: FakeClient
) -> None:
    """Across the run: the limit is shared, and a company never scraped is not recorded."""
    recorded: list[str] = []
    reported: dict[str, dict[str, Any]] = {}

    class RunClient:
        async def description_stored(self, url: str) -> bool:
            return False

        async def record_source_result(self, source_id: str, result: dict[str, Any]) -> None:
            recorded.append(source_id)

    async def no_sweep(http: object) -> Sweep:
        return Sweep()

    monkeypatch.setattr(run, "client", RunClient())
    monkeypatch.setattr(run, "sweep", no_sweep)
    monkeypatch.setattr(run, "COMPANIES_AT_ONCE", 1)
    monkeypatch.setitem(
        run.ADAPTERS, "workday", adapter_returning(Harvest(postings=[posting("R1"), posting("R2")]))
    )
    sources = [{"id": f"s{n}", "name": f"Co{n}", "platform": "workday"} for n in range(3)]

    await run.run_all(
        sources, FILTERS, on_result=lambda name, result: reported.update({name: result}), limit=2
    )

    assert len(fake.jobs) == 2
    assert recorded == ["s0"]
    assert reported["Co1"]["skipped"] and reported["Co2"]["skipped"]


def test_words_with_symbols_match_as_whole_words() -> None:
    """`\\b` fails around "+" and ".", so "C++" and ".NET" never matched a title."""
    filters = Filters(titles=["C++", ".NET", "Node.js"], locations=["India"], workdayMaxPages=1)
    assert filters.title_wanted("Senior C++ Engineer")
    assert filters.title_wanted("Full Stack (.NET, React)")
    assert filters.title_wanted("Node.js Developer")
    assert not filters.title_wanted("Nodejs-free role")


def test_a_skill_is_looked_for_in_the_description() -> None:
    filters = Filters(
        titles=["Full Stack"], skills=["Node.js", "MongoDB"], locations=["India"], workdayMaxPages=1
    )
    assert filters.skill_wanted("You will build APIs in Node.js and Express.")
    assert not filters.skill_wanted("You will build APIs in Java.")
    assert not Filters(titles=["x"], locations=["India"], workdayMaxPages=1).skill_wanted("Node.js")


def test_saved_skills_reach_the_run() -> None:
    filters = Filters.from_preferences(
        {"roles": ["Backend"], "skills": ["Node.js"], "locations": ["India"]}
    )
    assert filters.skills == ["Node.js"]
    assert Filters.from_preferences(None).skills == []
