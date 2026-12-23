"""Step records: only the allowed changes go through, and a late message changes nothing."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.job import Job
from modules.match import Match, pending_counts
from modules.progress import service as progress
from tests.test_search import add_job

START = {"state": "running", "runId": "run-1"}
DONE = {"state": "done"}


async def test_process_runs_then_finishes_and_marks_the_job_processed(
    signed_in: AsyncClient,
) -> None:
    job = await add_job(signed_in, "r1", "Engineer")

    started = await signed_in.post(f"/job/steps/process/{job}", json=START)
    assert started.status_code == 200, started.text
    assert started.json()["state"] == "running"
    assert started.json()["attempts"] == 1
    assert started.json()["runId"] == "run-1"
    assert started.json()["startedBy"] is not None
    assert (await signed_in.get(f"/job/getJob/{job}")).json()["processed"] is False

    finished = await signed_in.post(f"/job/steps/process/{job}", json=DONE)
    assert finished.json()["state"] == "done"
    assert finished.json()["finishedAt"] is not None
    assert (await signed_in.get(f"/job/getJob/{job}")).json()["processed"] is True


async def test_a_failed_process_leaves_the_job_unprocessed(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)

    failed = await signed_in.post(
        f"/job/steps/process/{job}", json={"state": "failed", "error": "details 422"}
    )
    assert failed.json()["error"] == "details 422"
    assert (await signed_in.get(f"/job/getJob/{job}")).json()["processed"] is False


async def test_a_failure_must_say_why(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)
    response = await signed_in.post(f"/job/steps/process/{job}", json={"state": "failed"})
    assert response.status_code == 422


async def test_a_repeated_message_is_409_and_changes_nothing(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")

    assert (await signed_in.post(f"/job/steps/process/{job}", json=DONE)).status_code == 409

    await signed_in.post(f"/job/steps/process/{job}", json=START)
    assert (await signed_in.post(f"/job/steps/process/{job}", json=START)).status_code == 409

    await signed_in.post(f"/job/steps/process/{job}", json=DONE)
    late = await signed_in.post(
        f"/job/steps/process/{job}", json={"state": "failed", "error": "late"}
    )
    assert late.status_code == 409
    stored = await Job.get(PydanticObjectId(job))
    assert stored is not None
    assert stored.steps.process.state == "done"
    assert stored.steps.process.error is None


async def test_a_retry_counts_its_attempt_and_clears_the_error(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)
    await signed_in.post(f"/job/steps/process/{job}", json={"state": "failed", "error": "boom"})

    retried = (await signed_in.post(f"/job/steps/process/{job}", json=START)).json()
    assert retried["state"] == "running"
    assert retried["attempts"] == 2
    assert retried["error"] is None
    assert retried["finishedAt"] is None


async def test_a_stuck_step_may_be_started_again(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)
    await Job.get_pymongo_collection().update_one(
        {"_id": PydanticObjectId(job)},
        {"$set": {"steps.process.startedAt": datetime.now(UTC) - timedelta(minutes=21)}},
    )

    restarted = await signed_in.post(f"/job/steps/process/{job}", json=START)
    assert restarted.status_code == 200, restarted.text
    assert restarted.json()["attempts"] == 2


async def test_a_job_stored_before_steps_existed_can_start(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await Job.get_pymongo_collection().update_one(
        {"_id": PydanticObjectId(job)}, {"$unset": {"steps": ""}}
    )
    started = await signed_in.post(f"/job/steps/process/{job}", json=START)
    assert started.status_code == 200, started.text
    assert started.json()["attempts"] == 1


async def test_an_unknown_job_is_404(signed_in: AsyncClient) -> None:
    missing = str(PydanticObjectId())
    assert (await signed_in.post(f"/job/steps/process/{missing}", json=START)).status_code == 404


async def test_starting_match_creates_an_unscored_row_nobody_reads_as_scored(
    signed_in: AsyncClient,
) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    started = await signed_in.post(f"/match/steps/{job}", json=START)
    assert started.status_code == 200, started.text

    assert (await signed_in.get(f"/match/getMatch/{job}")).status_code == 404
    unscored = (await signed_in.get("/match/unscored", params={"limit": 10})).json()
    assert [row["id"] for row in unscored["jobs"]] == [job]
    assert (await signed_in.get(f"/job/getJobDetails/{job}")).json()["match"] is None
    row = await Match.find_one(Match.jobId == PydanticObjectId(job))
    assert row is not None
    assert row.score is None
    assert (await pending_counts(row.userId)).keywordSelections == 0

    written = await signed_in.post("/match/writeMatch", json={"jobId": job, "score": 70})
    assert written.status_code == 201, written.text
    assert (await signed_in.get(f"/match/getMatch/{job}")).json()["score"] == 70
    finished = await signed_in.post(f"/match/steps/{job}", json=DONE)
    assert finished.json()["state"] == "done"


async def test_tailor_creates_the_application_and_prep_needs_one(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    prep = await signed_in.post(f"/application/steps/interviewPrep/{job}", json=START)
    assert prep.status_code == 404

    tailor = await signed_in.post(f"/application/steps/tailor/{job}", json=START)
    assert tailor.status_code == 200, tailor.text
    assert (await signed_in.post(f"/application/steps/interviewPrep/{job}", json=START)).json()[
        "state"
    ] == "running"


async def test_an_unknown_application_step_is_rejected(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    assert (await signed_in.post(f"/application/steps/apply/{job}", json=START)).status_code == 422


async def test_job_steps_gather_the_shared_step_and_yours(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    fresh = (await signed_in.get(f"/job/steps/{job}")).json()
    assert {name: step["state"] for name, step in fresh.items()} == {
        "process": "waiting",
        "match": "waiting",
        "tailor": "waiting",
        "interviewPrep": "waiting",
    }

    await signed_in.post(f"/job/steps/process/{job}", json=START)
    await signed_in.post(f"/job/steps/process/{job}", json=DONE)
    await signed_in.post(f"/match/steps/{job}", json=START)
    await signed_in.post(f"/application/steps/tailor/{job}", json=START)
    await signed_in.post(
        f"/application/steps/tailor/{job}", json={"state": "failed", "error": "tex broke"}
    )

    steps = (await signed_in.get(f"/job/steps/{job}")).json()
    assert steps["process"]["state"] == "done"
    assert steps["match"]["state"] == "running"
    assert steps["tailor"]["error"] == "tex broke"
    assert steps["interviewPrep"]["state"] == "waiting"


async def test_a_stuck_step_reads_as_failed(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)
    await Job.get_pymongo_collection().update_one(
        {"_id": PydanticObjectId(job)},
        {"$set": {"steps.process.startedAt": datetime.now(UTC) - timedelta(minutes=21)}},
    )

    process = (await signed_in.get(f"/job/steps/{job}")).json()["process"]
    assert process["state"] == "failed"
    assert process["error"] == "no word from the AI tier"
    assert (await signed_in.get("/progress/active")).json() == []


async def test_active_lists_running_and_just_finished_steps(signed_in: AsyncClient) -> None:
    first = await add_job(signed_in, "r1", "Engineer", company="Acme")
    second = await add_job(signed_in, "r2", "Analyst", company="Globex")
    await signed_in.post(f"/job/steps/process/{first}", json=START)
    await signed_in.post(f"/match/steps/{second}", json=START)
    await signed_in.post(f"/match/steps/{second}", json=DONE)

    active = (await signed_in.get("/progress/active")).json()
    assert [(row["jobId"], row["step"], row["state"]) for row in active] == [
        (first, "process", "running"),
        (second, "match", "done"),
    ]
    assert active[0]["title"] == "Engineer"
    assert active[1]["company"] == "Globex"


async def test_a_finished_step_drops_off_after_a_moment(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)
    await signed_in.post(f"/job/steps/process/{job}", json=DONE)
    await Job.get_pymongo_collection().update_one(
        {"_id": PydanticObjectId(job)},
        {"$set": {"steps.process.finishedAt": datetime.now(UTC) - timedelta(seconds=11)}},
    )
    assert (await signed_in.get("/progress/active")).json() == []


async def test_active_shows_only_your_steps(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/job/steps/process/{job}", json=START)
    await signed_in.post(f"/match/steps/{job}", json=START)

    other = await signed_in.post(
        "/account/signup",
        json={"name": "Other", "email": "other@example.com", "password": "correct-horse"},
    )
    signed_in.headers["Authorization"] = f"Bearer {other.json()['accessToken']}"
    assert (await signed_in.get("/progress/active")).json() == []
    others = (await signed_in.get(f"/job/steps/{job}")).json()
    assert others["process"]["state"] == "running"
    assert others["match"]["state"] == "waiting"


# --- the stream. Driven directly: the in-memory client reads a response to its end, and this
# one has none ---


async def user_id(client: AsyncClient) -> PydanticObjectId:
    job = await add_job(client, "whoami", "Probe")
    started = await client.post(f"/match/steps/{job}", json=START)
    await client.post(f"/match/steps/{job}", json=DONE)
    await Match.get_pymongo_collection().delete_many({"jobId": PydanticObjectId(job)})
    return PydanticObjectId(started.json()["startedBy"])


async def pushed(stream: AsyncIterator[str], within: float = 2) -> list[dict[str, Any]]:
    frame = await asyncio.wait_for(anext(stream), within)
    assert frame.startswith("data: ") and frame.endswith("\n\n")
    return json.loads(frame[len("data: ") :])


async def test_the_stream_pushes_each_start_and_finish(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer", company="Acme")
    stream = progress.stream_active(await user_id(signed_in))
    assert await pushed(stream) == []

    await signed_in.post(f"/match/steps/{job}", json=START)
    [row] = await pushed(stream)
    assert (row["jobId"], row["step"], row["state"]) == (job, "match", "running")
    assert (row["title"], row["company"]) == ("Engineer", "Acme")

    await signed_in.post(f"/match/steps/{job}", json=DONE)
    assert [row["state"] for row in await pushed(stream)] == ["done"]
    await stream.aclose()


async def test_a_change_between_two_reads_is_not_lost(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    stream = progress.stream_active(await user_id(signed_in))
    await pushed(stream)
    # Nobody is waiting on the stream while these two happen.
    await signed_in.post(f"/match/steps/{job}", json=START)
    await signed_in.post(f"/match/steps/{job}", json=DONE)
    assert [row["state"] for row in await pushed(stream)] == ["done"]
    await stream.aclose()


async def test_the_stream_drops_a_finished_step_by_itself(
    signed_in: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(progress, "RECENT", timedelta(seconds=0.5))
    job = await add_job(signed_in, "r1", "Engineer")
    me = await user_id(signed_in)
    await signed_in.post(f"/match/steps/{job}", json=START)
    await signed_in.post(f"/match/steps/{job}", json=DONE)
    stream = progress.stream_active(me)
    assert [row["state"] for row in await pushed(stream)] == ["done"]
    assert await pushed(stream) == []
    await stream.aclose()


async def test_the_stream_reports_a_step_that_becomes_stuck(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    me = await user_id(signed_in)
    await signed_in.post(f"/match/steps/{job}", json=START)
    almost = datetime.now(UTC) - timedelta(minutes=20) + timedelta(seconds=0.5)
    await Match.get_pymongo_collection().update_one(
        {"jobId": PydanticObjectId(job)}, {"$set": {"steps.match.startedAt": almost}}
    )
    stream = progress.stream_active(me)
    assert [row["state"] for row in await pushed(stream)] == ["running"]
    [row] = await pushed(stream)
    assert (row["state"], row["error"]) == ("failed", "no word from the AI tier")
    await stream.aclose()


async def test_the_stream_lists_only_your_steps(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    stream = progress.stream_active(PydanticObjectId())
    await pushed(stream)
    await signed_in.post(f"/match/steps/{job}", json=START)
    # Told that something changed, but not what.
    assert await pushed(stream) == []
    await stream.aclose()


async def test_a_quiet_stream_is_kept_alive_and_reads_nothing(
    signed_in: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(progress, "KEEPALIVE_SECONDS", 0.01)
    stream = progress.stream_active(await user_id(signed_in))
    await pushed(stream)

    async def unexpected(_: PydanticObjectId) -> None:
        raise AssertionError("read with nothing changed")

    monkeypatch.setattr(progress, "active_steps", unexpected)
    assert [await anext(stream) for _ in range(3)] == [": keepalive\n\n"] * 3
    await stream.aclose()


async def test_the_stream_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/progress/streamActive")).status_code == 401
