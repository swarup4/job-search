"""Everything done to a stored job after discovery, behind one Analyze button.

`enrich` runs the first two steps alone, for the Enrich button: the posting is read and
its fields filled so Search can filter on them, with no match. Analyze then finds the
brief stored and only runs the match.

Three steps, each standing alone so one failing does not cost the others. The job
page renders the stored markdown itself, so no HTML is produced here:

| step      | writes                                   | model                       |
|-----------|------------------------------------------|-----------------------------|
| techStack | the job's technologies, from the brief   | the LLM, once               |
| details   | experience, salary, work mode, job type  | none: copied from the brief |
| match     | score, keywords, risks, via `rectify`,   | the LLM, once               |
|           | reusing the same brief                   |                             |

The posting is read by the model once. The brief that read carries the tech stack and
the four details, each already checked against the posting, so the details step is a
copy and not a second reading. A field the board already supplied is never overwritten.

Nothing is paid for twice: each step skips what is already stored (the four details,
a tech stack already read, even an empty one, your match) and a job with all of them
is skipped whole.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, Field

from agents import matching
from agents import steps as step_records
from agents.details import DETAIL_FIELDS
from config.config import CONFIG
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

QUEUE_CHECK_SECONDS = CONFIG["analysis"]["queue_check_seconds"]


class StepResult(BaseModel):
    ok: bool
    note: str | None = None


class AnalysisOutcome(BaseModel):
    """One job's analysis, as a run report shows it."""

    jobId: str
    title: str = ""
    company: str = ""
    score: int | None = None
    steps: dict[str, StepResult] = Field(default_factory=dict)
    # Set when nothing could run at all — no description to analyze.
    error: str | None = None
    # Set when nothing needed to run — the job was analyzed before.
    skipped: str | None = None


# Called with each step as it starts and ends, so a watcher can show progress live.
OnEvent = Callable[[dict[str, Any]], None]


def _ignore(event: dict[str, Any]) -> None:
    return None


class _Steps:
    """Runs a job's steps, announcing each as it starts and ends."""

    def __init__(self, job_id: str, on_event: OnEvent) -> None:
        self.job_id, self.on_event = job_id, on_event

    async def run(self, name: str, work: Any) -> StepResult:
        self.on_event({"type": "step_started", "jobId": self.job_id, "step": name})
        return self.done(name, await _step(work))

    def done(self, name: str, result: StepResult) -> StepResult:
        self.on_event({"type": "step", "jobId": self.job_id, "step": name, **result.model_dump()})
        return result


async def _start(job_id: str, on_event: OnEvent) -> tuple[dict[str, Any], AnalysisOutcome]:
    job = await client.get_job(job_id)
    on_event(
        {"type": "job_started", "jobId": job_id, "title": job["title"], "company": job["company"]}
    )
    return job, AnalysisOutcome(jobId=job_id, title=job["title"], company=job["company"])


async def _read(
    job: dict[str, Any], outcome: AnalysisOutcome, steps: _Steps, run_id: str | None
) -> tuple[bool, matching.Brief | None]:
    """The techStack and details steps: together, the job's shared Process step, recorded
    on the server unless the job is processed already. False when there is no posting
    text to read."""
    record = step_records.process(job["id"])
    recording = not job.get("processed") and await step_records.start(record, run_id)
    try:
        readable, brief = await _read_posting(job, outcome, steps)
    except Exception as error:
        if recording:
            await step_records.finish(record, error=f"{type(error).__name__}: {error}")
        raise
    if recording:
        failed = [
            f"{name}: {result.note}" for name, result in outcome.steps.items() if not result.ok
        ]
        await step_records.finish(record, error=outcome.error or "; ".join(failed) or None)
    return readable, brief


async def _read_posting(
    job: dict[str, Any], outcome: AnalysisOutcome, steps: _Steps
) -> tuple[bool, matching.Brief | None]:
    description = await client.get_description_for_job(job["id"])
    text = (description or {}).get("jdText", "").strip()
    if not description or not text:
        outcome.error = "no job description is stored for this job"
        return False, None

    # Read once, here, and handed to every later step.
    briefs: list[matching.Brief] = []
    outcome.steps["techStack"] = await steps.run("techStack", _tech_stack(job, description, briefs))
    brief = briefs[0] if briefs else None
    outcome.steps["details"] = await steps.run("details", _details(job, brief))
    return True, brief


async def enrich(
    job_id: str, on_event: OnEvent = _ignore, run_id: str | None = None
) -> AnalysisOutcome:
    """Read the posting and fill the job's tech stack and details. No match. A job the
    server marks processed is skipped whole: no model call, nothing written."""
    job, outcome = await _start(job_id, on_event)
    if job.get("processed"):
        outcome.skipped = "already processed"
        return outcome
    await _read(job, outcome, _Steps(job_id, on_event), run_id)
    return outcome


async def analyze(
    job_id: str, on_event: OnEvent = _ignore, run_id: str | None = None
) -> AnalysisOutcome:
    job, outcome = await _start(job_id, on_event)
    steps = _Steps(job_id, on_event)

    existing = await _existing_match(job_id)
    if existing is not None:
        outcome.score = existing.get("score")
        if job.get("techStack") is not None:
            outcome.skipped = "already analyzed"
            return outcome

    readable, brief = await _read(job, outcome, steps, run_id)
    if not readable:
        return outcome

    if existing is not None:
        outcome.steps["match"] = steps.done("match", StepResult(ok=True, note="already matched"))
        return outcome
    match: dict[str, Any] = {}
    outcome.steps["match"] = await steps.run("match", _match(job_id, brief, match, run_id))
    outcome.score = match.get("score")
    return outcome


async def analyze_many(
    take: Callable[[], Awaitable[str | None]],
    on_result: Callable[[AnalysisOutcome], None] | None = None,
    at_once: int = 2,
    on_event: OnEvent = _ignore,
    run_id: str | None = None,
) -> None:
    """Analyze what `take` hands out, a few jobs at a time, until it has none and none are
    in hand. A free slot keeps asking, so a job queued mid-run does not wait for the others.

    A local model serves one request at a time, so more than a few only queues at Ollama
    while holding more jobs half-done."""

    async def one(job_id: str) -> None:
        outcome = await analyze(job_id, on_event, run_id)
        if on_result is not None:
            on_result(outcome)

    in_hand: set[asyncio.Task[None]] = set()
    try:
        while True:
            while len(in_hand) < at_once and (job_id := await take()) is not None:
                in_hand.add(asyncio.create_task(one(job_id)))
            if not in_hand:
                return
            finished, in_hand = await asyncio.wait(
                in_hand, timeout=QUEUE_CHECK_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
            for task in finished:
                task.result()
    finally:
        for task in in_hand:
            task.cancel()


# --- the steps -----------------------------------------------------------------


async def _existing_match(job_id: str) -> dict[str, Any] | None:
    try:
        return await client.get_match(job_id)
    except JobPilotApiError as error:
        if error.status == 404:
            return None
        raise


async def _step(work: Any) -> StepResult:
    """Run one step; a failure is recorded, not raised — except a dead token, which
    fails every later call the same way and so ends the whole run."""
    try:
        note = await work
    except JobPilotApiError as error:
        if error.status == 401:
            raise
        logger.error("analysis step failed: %s", error)
        return StepResult(ok=False, note=str(error)[:200])
    except Exception as error:  # one step's failure must not stop the rest
        logger.exception("analysis step failed")
        return StepResult(ok=False, note=f"{type(error).__name__}: {error}"[:200])
    return StepResult(ok=True, note=note)


async def _tech_stack(
    job: dict[str, Any], description: dict[str, Any], into: list[matching.Brief]
) -> str:
    """The posting's brief, stored or freshly read, and the stack it names."""
    brief = await matching.ensure_brief(description)
    into.append(brief)
    if job.get("techStack") is not None:
        return "already read"
    stack = matching.tech_stack(brief.requirements)
    await client.update_job(job["id"], {"techStack": stack})
    return f"{len(stack)} technologies" if stack else "names no technology"


async def _details(job: dict[str, Any], brief: matching.Brief | None) -> str:
    """Copy what the brief read. No model: the brief checked each value against the
    posting when it was built."""
    if all(job.get(field) for field in DETAIL_FIELDS):
        return "all details already known"
    if brief is None:
        return "the posting could not be read"
    # The board's own values win: only fields the job does not have yet are written.
    changes = {
        field: value
        for field, value in brief.details().as_job_fields().items()
        if not job.get(field)
    }
    if changes:
        await client.update_job(job["id"], changes)
        return "filled " + ", ".join(sorted(changes))
    return "nothing new stated"


async def _match(
    job_id: str, brief: matching.Brief | None, into: dict[str, Any], run_id: str | None
) -> str:
    match = await matching.rectify(job_id, brief, run_id)
    into.update(match)
    return f"score {match.get('score')}"
