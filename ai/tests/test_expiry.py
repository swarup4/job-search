"""Deadlines read from the posting, and the expiry sweep that asks Workday whether a
stored posting is still up."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx
import pytest

from agents.details import (
    MAX_EXPERIENCE,
    MAX_SALARY,
    JobDetails,
    clip,
    parse_deadline,
    verify_details,
)
from sources import expiry
from sources.expiry import detail_url, still_listed, sweep
from sources.http import Fetcher

LIVE = "https://acme.wd3.myworkdayjobs.com/Careers/job/Pune/Engineer_R1"
GONE = "https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/Pune/Engineer_R2"
CLOSED = "https://acme.wd3.myworkdayjobs.com/Careers/job/Pune/Engineer_R3"
DOWN = "https://acme.wd3.myworkdayjobs.com/Careers/job/Pune/Engineer_R4"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Applications close on 15th December, 2026.", date(2026, 12, 15)),
        ("Apply by Dec. 15 2026", date(2026, 12, 15)),
        ("Deadline: 2026-12-15", date(2026, 12, 15)),
        ("Closes 12/11/2026", None),
        ("Apply by 31 February 2026", None),
        ("Apply soon", None),
        (None, None),
    ],
)
def test_only_an_unambiguous_date_is_read(text: str | None, expected: date | None) -> None:
    assert parse_deadline(text) == expected


def test_a_deadline_reaches_the_job_only_if_the_posting_says_it() -> None:
    posting = "Hybrid in Pune. Apply by 15 December 2026."
    stated = verify_details(JobDetails(deadline="Apply by 15 December 2026"), posting)
    invented = verify_details(JobDetails(deadline="Apply by 1 January 2027"), posting)

    assert stated.as_job_fields() == {"deadlineAt": "2026-12-15"}
    assert invented.deadline is None and invented.as_job_fields() == {}


def test_long_experience_and_salary_are_cut_to_what_the_server_takes() -> None:
    experience = "Minimum of 10 years in solution architecture, with at least 5 in cloud platforms"
    salary = "Competitive base salary with annual performance bonus, stock options and a generous relocation package"
    fields = JobDetails(experience=experience, salary=salary).as_job_fields()

    assert fields["experienceBand"] == "Minimum of 10 years in solution architecture, with at least…"
    assert len(fields["experienceBand"]) <= MAX_EXPERIENCE
    assert len(fields["salaryText"]) <= MAX_SALARY and fields["salaryText"].endswith("…")


def test_short_text_is_left_alone() -> None:
    assert clip("6-10 years", MAX_EXPERIENCE) == "6-10 years"
    assert clip(None, MAX_EXPERIENCE) is None
    assert clip("x" * 70, MAX_EXPERIENCE) == "x" * 59 + "…"


def test_the_detail_url_is_built_from_the_listing_url() -> None:
    assert detail_url(GONE) == (
        "https://acme.wd3.myworkdayjobs.com/Careers/",
        "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Careers/job/Pune/Engineer_R2",
    )
    assert detail_url("https://jobs.example/r1") is None


def board(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("robots.txt"):
        return httpx.Response(404)
    if path.endswith("Engineer_R1"):
        return httpx.Response(200, json={"jobPostingInfo": {"posted": True, "canApply": True}})
    if path.endswith("Engineer_R2"):
        return httpx.Response(404)
    if path.endswith("Engineer_R3"):
        return httpx.Response(200, json={"jobPostingInfo": {"posted": True, "canApply": False}})
    return httpx.Response(500)


async def test_the_board_answer_decides_listed_or_not() -> None:
    async with Fetcher(transport=httpx.MockTransport(board)) as http:
        assert await still_listed(http, LIVE) is True
        assert await still_listed(http, GONE) is False
        assert await still_listed(http, CLOSED) is False
        # A server error is no answer: the job is asked about again later.
        assert await still_listed(http, DOWN) is None


async def test_the_sweep_records_every_answer_and_skips_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    updates: dict[str, dict[str, Any]] = {}

    class Api:
        async def expiry_candidates(self, limit: int, stale_days: int) -> list[dict[str, str]]:
            return [
                {"id": "live", "listingUrl": LIVE},
                {"id": "gone", "listingUrl": GONE},
                {"id": "down", "listingUrl": DOWN},
            ]

        async def update_job(self, job_id: str, changes: dict[str, Any]) -> None:
            updates[job_id] = changes

    monkeypatch.setattr(expiry, "client", Api())
    async with Fetcher(transport=httpx.MockTransport(board)) as http:
        result = await sweep(http)

    assert (result.checked, result.expired, result.unanswered) == (2, 1, 1)
    assert set(updates) == {"live", "gone"}
    assert "expiredAt" not in updates["live"] and "checkedAt" in updates["live"]
    assert updates["gone"]["expiredAt"] == updates["gone"]["checkedAt"]
