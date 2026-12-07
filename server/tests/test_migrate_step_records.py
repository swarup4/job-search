"""The step backfill: done where the data shows a step ran, untouched everywhere else."""

from __future__ import annotations

from beanie import PydanticObjectId
from httpx import AsyncClient

from migrate_step_records import migrate
from modules.application import Application
from modules.job import Job
from modules.match import Match
from tests.test_interview_prep import PACK
from tests.test_search import add_job


async def _as_before_steps(job: str) -> None:
    """Strips every step record, as a row stored before them would be."""
    for document in (Job, Match, Application):
        field = "_id" if document is Job else "jobId"
        await document.get_pymongo_collection().update_many(
            {field: PydanticObjectId(job)}, {"$unset": {"steps": ""}}
        )


async def test_steps_are_backfilled_from_existing_data(signed_in: AsyncClient) -> None:
    read = await add_job(signed_in, "r1", "Engineer")
    unread = await add_job(signed_in, "r2", "Analyst")
    await signed_in.patch(f"/job/updateJob/{read}", json={"techStack": ["Python"]})
    await signed_in.post("/match/writeMatch", json={"jobId": read, "score": 80})
    await signed_in.post(f"/application/shortlist/{read}")
    await signed_in.put(f"/application/prep/{read}", json=PACK)
    await signed_in.post(f"/application/shortlist/{unread}")
    await _as_before_steps(read)
    await _as_before_steps(unread)

    db = Job.get_pymongo_collection().database
    planned = await migrate(db, apply=False)
    assert planned == {
        "jobs.steps.process": 1,
        "matches.steps.match": 1,
        "applications.steps.tailor": 0,
        "applications.steps.interviewPrep": 1,
    }
    assert (await signed_in.get(f"/job/steps/{read}")).json()["process"]["state"] == "waiting"

    assert await migrate(db, apply=True) == planned
    steps = (await signed_in.get(f"/job/steps/{read}")).json()
    assert steps["process"]["state"] == "done"
    assert steps["process"]["startedAt"] is None
    assert steps["match"]["state"] == "done"
    assert steps["tailor"]["state"] == "waiting"
    assert steps["interviewPrep"]["state"] == "done"
    untouched = (await signed_in.get(f"/job/steps/{unread}")).json()
    assert {step["state"] for step in untouched.values()} == {"waiting"}

    assert set((await migrate(db, apply=True)).values()) == {0}


async def test_a_step_already_recorded_is_left_alone(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.patch(f"/job/updateJob/{job}", json={"techStack": ["Python"]})
    await signed_in.post(f"/job/steps/process/{job}", json={"state": "running"})

    await migrate(Job.get_pymongo_collection().database, apply=True)
    assert (await signed_in.get(f"/job/steps/{job}")).json()["process"]["state"] == "running"


async def test_a_waiting_step_with_its_output_stored_is_backfilled(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post("/match/writeMatch", json={"jobId": job, "score": 80})
    assert (await signed_in.get(f"/job/steps/{job}")).json()["match"]["state"] == "waiting"

    await migrate(Job.get_pymongo_collection().database, apply=True)
    assert (await signed_in.get(f"/job/steps/{job}")).json()["match"]["state"] == "done"
