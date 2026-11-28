"""Insights: the funnel, replies by source, days per stage, and what went quiet."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.application import Application
from tests.test_board import user_id
from tests.test_search import add_job

NOW = datetime.now(UTC)


def ago(days: float) -> datetime:
    return NOW - timedelta(days=days)


async def application(
    client: AsyncClient, ref: str, *, source: str = "career_page", **fields: object
) -> None:
    job = await add_job(client, ref, f"Engineer {ref}", source=source)
    db = Application.get_pymongo_collection().database
    await db.applications.insert_one(
        {
            "userId": await user_id(client),
            "jobId": PydanticObjectId(job),
            "ats": "other",
            "status": "shortlisted",
            "fieldsFilled": [],
            "screeningAnswers": [],
            "approvedByUser": False,
            "history": [],
            "shortlistedAt": ago(30),
            **fields,
        }
    )


async def test_the_funnel_counts_every_stage_an_application_reached(
    signed_in: AsyncClient,
) -> None:
    await application(signed_in, "r1")
    await application(signed_in, "r2", status="staged", stagedAt=ago(28))
    await application(
        signed_in,
        "r3",
        status="interview",
        stagedAt=ago(28),
        submittedAt=ago(25),
        history=[{"status": "applied", "at": ago(25)}, {"status": "interview", "at": ago(20)}],
    )

    body = (await signed_in.get("/application/insights")).json()

    # The interview row counts at screening too, though it skipped straight past it.
    assert {step["stage"]: step["count"] for step in body["funnel"]} == {
        "shortlisted": 3,
        "staged": 2,
        "applied": 1,
        "screening": 1,
        "interview": 1,
        "offer": 0,
    }


async def test_replies_are_counted_per_source(signed_in: AsyncClient) -> None:
    applied = {"status": "applied", "at": ago(20)}
    await application(
        signed_in, "r1", status="rejected", submittedAt=ago(20),
        history=[applied, {"status": "rejected", "at": ago(15)}],
    )  # fmt: skip
    await application(signed_in, "r2", status="applied", submittedAt=ago(20), history=[applied])
    await application(
        signed_in, "r3", source="linkedin", status="screening", submittedAt=ago(20),
        history=[applied, {"status": "viewed", "at": ago(18)}],
    )  # fmt: skip

    rates = {
        row["source"]: row
        for row in (await signed_in.get("/application/insights")).json()["responseBySource"]
    }

    assert (rates["career_page"]["submitted"], rates["career_page"]["responded"]) == (2, 1)
    assert rates["career_page"]["rate"] == 0.5
    assert rates["linkedin"]["rate"] == 1.0


async def test_median_days_are_measured_to_the_next_move(signed_in: AsyncClient) -> None:
    await application(
        signed_in, "r1", status="applied", shortlistedAt=ago(10), stagedAt=ago(8),
        submittedAt=ago(6), history=[{"status": "applied", "at": ago(6)}],
    )  # fmt: skip
    await application(
        signed_in, "r2", status="applied", shortlistedAt=ago(10), stagedAt=ago(6),
        submittedAt=ago(5), history=[{"status": "applied", "at": ago(5)}],
    )  # fmt: skip

    days = (await signed_in.get("/application/insights")).json()["medianDays"]

    assert days["shortlisted"] == 3.0
    assert days["staged"] == 1.5
    # Nothing has left Applied yet.
    assert days["applied"] is None


async def test_open_applications_quiet_for_ten_days_are_listed(signed_in: AsyncClient) -> None:
    await application(
        signed_in, "r1", status="applied", submittedAt=ago(14), lastActivityAt=ago(12),
        history=[{"status": "applied", "at": ago(14)}],
    )  # fmt: skip
    await application(
        signed_in, "r2", status="applied", submittedAt=ago(3),
        history=[{"status": "applied", "at": ago(3)}],
    )  # fmt: skip
    await application(
        signed_in, "r3", status="rejected", submittedAt=ago(40), lastActivityAt=ago(30),
        history=[{"status": "rejected", "at": ago(30)}],
    )  # fmt: skip

    body = (await signed_in.get("/application/insights")).json()

    assert [row["title"] for row in body["quiet"]] == ["Engineer r1"]
    assert body["quiet"][0]["daysQuiet"] == 12
    assert body["quietAfterDays"] == 10


async def test_no_applications_is_an_empty_report(signed_in: AsyncClient) -> None:
    body = (await signed_in.get("/application/insights")).json()
    assert all(step["count"] == 0 for step in body["funnel"])
    assert body["responseBySource"] == [] and body["quiet"] == []
