import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from beanie import PydanticObjectId
from pydantic import TypeAdapter

from config.config import CONFIG
from modules.application import Application
from modules.job import Job
from modules.match import Match
from modules.progress.models import ActiveStep
from modules.step import STALE_AFTER, Step, StepState, as_reported, watch_steps

StepName = Literal["process", "match", "tailor", "interviewPrep"]

RECENT = timedelta(seconds=CONFIG["progress"]["recent_seconds"])
KEEPALIVE_SECONDS = CONFIG["progress"]["keepalive_seconds"]

_ACTIVE = TypeAdapter(list[ActiveStep])


def _live(path: str, since: datetime) -> dict[str, Any]:
    return {
        "$or": [
            {f"{path}.state": StepState.RUNNING.value},
            {f"{path}.finishedAt": {"$gte": since}},
        ]
    }


async def active_steps(user_id: PydanticObjectId) -> list[ActiveStep]:
    """Your running steps and those that just finished, oldest start first. Process is
    shared, so it counts as yours when you started it."""
    now = datetime.now(UTC)
    since = now - RECENT
    found: list[tuple[PydanticObjectId, StepName, dict[str, Any]]] = []

    jobs = Job.get_pymongo_collection().find(
        {"steps.process.startedBy": user_id, **_live("steps.process", since)},
        {"steps.process": 1},
    )
    found += [(row["_id"], "process", row["steps"]["process"]) async for row in jobs]

    matches = Match.get_pymongo_collection().find(
        {"userId": user_id, **_live("steps.match", since)}, {"jobId": 1, "steps.match": 1}
    )
    found += [(row["jobId"], "match", row["steps"]["match"]) async for row in matches]

    application_steps: tuple[StepName, ...] = ("tailor", "interviewPrep")
    for name in application_steps:
        applications = Application.get_pymongo_collection().find(
            {"userId": user_id, **_live(f"steps.{name}", since)},
            {"jobId": 1, f"steps.{name}": 1},
        )
        found += [(row["jobId"], name, row["steps"][name]) async for row in applications]

    titles = {
        row["_id"]: row
        async for row in Job.get_pymongo_collection().find(
            {"_id": {"$in": [job_id for job_id, _, _ in found]}}, {"title": 1, "company": 1}
        )
    }

    active: list[ActiveStep] = []
    for job_id, name, raw in found:
        step = as_reported(Step(**raw), now)
        finished = step.finishedAt
        # A stuck step reads as failed when it went quiet, long ago: not news any more.
        if step.state != StepState.RUNNING and (finished is None or finished < since):
            continue
        job = titles.get(job_id, {})
        active.append(
            ActiveStep(
                jobId=job_id,
                step=name,
                title=job.get("title", ""),
                company=job.get("company", ""),
                **step.model_dump(exclude={"startedBy"}),
            )
        )
    epoch = datetime.min.replace(tzinfo=UTC)
    return sorted(active, key=lambda item: item.startedAt or epoch)


async def stream_active(user_id: PydanticObjectId) -> AsyncIterator[str]:
    """`active_steps` as server-sent events: now, on every step change, and when the clock
    alone changes the answer. Sent even if your list is the same, because a job page also
    shows the shared Process step, which another account may have started."""
    with watch_steps() as changed:
        while True:
            # Cleared before the read, so a change during it sends again.
            changed.clear()
            steps = await active_steps(user_id)
            yield f"data: {_ACTIVE.dump_json(steps).decode()}\n\n"
            due = _next_due(steps)
            while not changed.is_set() and (due is None or datetime.now(UTC) < due):
                wait = KEEPALIVE_SECONDS
                if due is not None:
                    wait = min(wait, max((due - datetime.now(UTC)).total_seconds(), 0))
                try:
                    await asyncio.wait_for(changed.wait(), wait)
                except TimeoutError:
                    if wait == KEEPALIVE_SECONDS:
                        yield ": keepalive\n\n"


def _next_due(steps: list[ActiveStep]) -> datetime | None:
    """When a listed step next changes with nothing written: a finished one drops off, a
    running one becomes stuck. Just past the limit, which itself still counts as inside."""
    ends = [
        step.finishedAt + RECENT if step.finishedAt else step.startedAt + STALE_AFTER
        for step in steps
        if step.finishedAt or step.startedAt
    ]
    return min(ends) + timedelta(milliseconds=50) if ends else None
