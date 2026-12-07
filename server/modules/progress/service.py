from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from beanie import PydanticObjectId

from modules.application import Application
from modules.job import Job
from modules.match import Match
from modules.progress.models import ActiveStep
from modules.step import Step, StepState, as_reported

StepName = Literal["process", "match", "tailor", "interviewPrep"]

# Long enough for a page polling every 3 s to see a step finish at least once.
RECENT = timedelta(seconds=10)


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
        if finished is not None and finished.tzinfo is None:
            finished = finished.replace(tzinfo=UTC)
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
    return sorted(
        active,
        key=lambda item: (item.startedAt or epoch).replace(tzinfo=UTC),
    )
