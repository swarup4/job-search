"""The Analyze buttons: one job from its page, or the newest few you have not scored yet.

Same shape as a discovery run — the dashboard's token is used for this run only and
the work happens in the background. `start` begins one (or hands back yours, if going);
progress is pushed as server-sent events from `events`, one per step as it starts and
ends, from `run_started`, which carries the run. One run at a time, since two would only
compete for the same local model: Analyze on another job while your run is going queues
that job into it, behind those already waiting.

The work runs in the Taskiq worker (see api/runs.py), so reloading the API leaves a run
going.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import Request, Response

from agents import analysis
from agents.analysis import AnalysisOutcome
from api.analysis.models import AnalysisRequest, AnalysisRun
from api.runs import RunStore
from api.usage import store_usage
from config import broker as queue
from config.config import CONFIG
from config.errors import BadGateway, Invalid
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

BUSY = "an analysis run is already in progress"
EXPIRED = "Your session expired mid-run. Run again — finished jobs keep their results."


def _done(run: AnalysisRun, usage: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "run_done", "status": run.status, "error": run.error,
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None, "usage": usage,
    }  # fmt: skip


store = RunStore("analysis", AnalysisRun, _done)


# The "already running?" check and the claim are split by awaits, so without this two
# quick clicks both pass the check and start two runs.
_starting = asyncio.Lock()


async def start(token: str, account_id: str, request: AnalysisRequest) -> tuple[AnalysisRun, bool]:
    """The run, and whether this call started it — False when yours was already going."""
    async with _starting:
        return await _start(token, account_id, request)


async def _start(token: str, account_id: str, request: AnalysisRequest) -> tuple[AnalysisRun, bool]:
    job_ids = list(dict.fromkeys(request.jobIds or []))
    going = await store.running(account_id, BUSY)
    if going is not None:
        job_ids = await _queue(going, job_ids)
        if not job_ids:
            return going, False
        # The run closed as these arrived: they get a run of their own once it has ended.
        while await store.running(account_id, BUSY) is not None:
            await asyncio.sleep(0.05)

    if not job_ids:
        try:
            newest = await client.list_unscored_jobs(limit=request.newest or 1)
        except (JobPilotApiError, httpx.HTTPError) as error:
            raise BadGateway(f"could not list jobs: {error}") from error
        job_ids = [job["id"] for job in newest]
        if not job_ids:
            raise Invalid("no new jobs to analyze")

    run = AnalysisRun(
        id=uuid.uuid4().hex,
        status="running",
        jobIds=job_ids,
        atOnce=CONFIG["analysis"]["parallel_jobs"],
        startedAt=datetime.now(UTC),
    )
    await store.write(run.id, "queue", "rpush", *job_ids)
    await store.begin(run, account_id)
    await process.kiq(run.id, token)
    return run, True


async def _queue(run: AnalysisRun, job_ids: list[str]) -> list[str]:
    """Add the jobs not already waiting or in hand; one that finished may go again.
    Answers those the run closed too early to take.

    `closed` settles the race with a run that is ending: the worker sets it before its last
    look at the queue, and this reads it after adding, so one of the two sees the other."""
    unfinished = Counter(run.jobIds) - Counter(result.jobId for result in run.results)
    fresh = [job_id for job_id in job_ids if job_id not in unfinished]
    if not fresh:
        return []
    key = store.key(run.id, "queue")
    await store.write(run.id, "queue", "rpush", *fresh)
    if await queue.redis.exists(store.key(run.id, "closed")):
        # Those no longer in the queue were taken after all.
        left = [job_id for job_id in fresh if await queue.redis.lrem(key, 0, job_id)]
        if left:
            return left
    run.jobIds.extend(fresh)
    await store.save(run, "jobIds")
    await store.emit(run.id, {"type": "queued", "jobIds": fresh})
    return []


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    return await store.events(request, account_id, last_event_id)


# --- in the worker ----------------------------------------------------------------


@queue.broker.task(task_name="analysis.process", ack_type="when_received")
async def process(run_id: str, token: str) -> None:
    run = await store.claim(run_id)
    if run is not None:
        await _execute(run, token)


async def _execute(run: AnalysisRun, token: str) -> None:
    out = store.writer(run)
    client.set_token(token)
    out.emit({"type": "run_started", "run": run.model_dump(mode="json")})

    def finished(outcome: AnalysisOutcome) -> None:
        run.results.append(outcome)
        out.record(outcome)
        out.emit({"type": "job_done", **outcome.model_dump()})

    waiting, closed = store.key(run.id, "queue"), store.key(run.id, "closed")

    async def take() -> str | None:
        return await queue.redis.lpop(waiting)

    with track_usage() as usage:
        try:
            await client.use_run_token()
            while True:
                await analysis.analyze_many(
                    take,
                    on_result=finished,
                    at_once=run.atOnce,
                    on_event=out.emit,
                    run_id=run.id,
                )
                await store.write(run.id, "closed", "set", "1")
                if not await queue.redis.llen(waiting):
                    break
                await queue.redis.delete(closed)
            run.status = "done"
        except JobPilotApiError as error:
            run.status = "failed"
            run.error = EXPIRED if error.status == 401 else str(error)[:300]
            if error.status != 401:
                logger.error("analysis run %s failed: %s", run.id, error)
        except Exception as error:  # a background task has no caller to raise to
            logger.exception("analysis run %s failed", run.id)
            run.status = "failed"
            run.error = f"{type(error).__name__}: {error}"[:300]
        finally:
            await store.write(run.id, "closed", "set", "1")
            run.finishedAt = datetime.now(UTC)
            logger.info(
                "analysis run %s: %d jobs, tokens %s", run.id, len(run.results), usage.summary()
            )
            await out.finish(_done(run, usage.summary()))
            await store_usage("analysis", run.id, usage)
