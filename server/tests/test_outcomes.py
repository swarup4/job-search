"""Outcomes after applying: every move is dated, and what was sent is kept as it was."""

from __future__ import annotations

from datetime import UTC, datetime

from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.application import Application
from tests.test_board import application_for, stage, user_id
from tests.test_search import add_job


async def store_resume(client: AsyncClient, job_id: str, version: int, tex: str) -> None:
    db = Application.get_pymongo_collection().database
    await db.resumes.insert_one(
        {
            "userId": await user_id(client),
            "jobId": PydanticObjectId(job_id),
            "tex": tex,
            "version": version,
            "createdAt": datetime.now(UTC),
        }
    )


async def move(client: AsyncClient, application_id: str, status: str, **extra: object) -> dict:
    response = await client.patch(
        f"/application/status/{application_id}", json={"status": status, **extra}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def staged_application(
    client: AsyncClient, posting: str = "Build RAG agents."
) -> tuple[str, str]:
    job = await add_job(client, "r1", "Engineer", text=posting)
    await stage(client, job)
    row = await application_for(client, job)
    return job, row["id"]


async def test_every_move_is_kept_in_order(signed_in: AsyncClient) -> None:
    _, application = await staged_application(signed_in)

    await move(signed_in, application, "applied", confirmedByUser=True)
    await move(signed_in, application, "screening", note="Recruiter call booked")
    body = await move(signed_in, application, "interview", round=2, note="System design")

    assert [entry["status"] for entry in body["history"]] == ["applied", "screening", "interview"]
    assert body["history"][1]["note"] == "Recruiter call booked"
    assert body["history"][2]["round"] == 2


async def test_submitting_pins_the_resume_and_copies_the_posting(signed_in: AsyncClient) -> None:
    job, application = await staged_application(signed_in, "Build RAG agents in Python.")
    await store_resume(signed_in, job, 1, "\\documentclass{article} v1")
    await store_resume(signed_in, job, 2, "\\documentclass{article} v2")

    body = await move(signed_in, application, "applied", confirmedByUser=True)
    assert body["submittedResumeVersion"] == 2

    # A later resume and a re-applied status change nothing about what was sent.
    await store_resume(signed_in, job, 3, "\\documentclass{article} v3")
    await move(signed_in, application, "applied", confirmedByUser=True)

    record = (await signed_in.get(f"/application/submitted/{application}")).json()
    assert (record["resumeVersion"], record["resumeTex"]) == (2, "\\documentclass{article} v2")
    assert "Build RAG agents in Python." in record["postingText"]


async def test_a_closed_application_has_no_follow_up(signed_in: AsyncClient) -> None:
    _, application = await staged_application(signed_in)
    applied = await move(signed_in, application, "applied", confirmedByUser=True)
    assert applied["followUpDueAt"] is not None

    quiet = await move(signed_in, application, "no_response")
    assert quiet["followUpDueAt"] is None


async def test_screening_counts_in_the_applied_column(signed_in: AsyncClient) -> None:
    _, application = await staged_application(signed_in)
    await move(signed_in, application, "applied", confirmedByUser=True)
    await move(signed_in, application, "screening")

    columns = (await signed_in.get("/application/board")).json()["columns"]
    assert columns["applied"]["count"] == 1


async def test_the_tracker_carries_the_history(signed_in: AsyncClient) -> None:
    _, application = await staged_application(signed_in)
    await move(signed_in, application, "applied", confirmedByUser=True)
    await move(signed_in, application, "rejected", note="Went with an internal hire")

    row = (await signed_in.get("/application/tracker")).json()["submitted"][0]
    assert [entry["status"] for entry in row["history"]] == ["applied", "rejected"]


async def test_another_accounts_record_is_not_found(signed_in: AsyncClient) -> None:
    _, application = await staged_application(signed_in)
    other = await signed_in.post(
        "/account/signup",
        json={"name": "Other", "email": "other@example.com", "password": "correct-horse"},
    )
    headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    response = await signed_in.get(f"/application/submitted/{application}", headers=headers)
    assert response.status_code == 404
