"""Read unread postings into their fields — the Process buttons on Unprocessed and
Search:

    curl -X POST http://127.0.0.1:8001/api/runs/enrichment/start -H "Authorization: Bearer <token>"

With no body the run takes every unread job, until none is left or you stop it. With
`{"jobIds": [...]}` it takes only those, in order. Either way, `PARALLEL_JOBS` jobs side by
side: each is one BRIEF call, and its tech stack, experience, salary, work mode, job
type and deadline are written to the job so Search can filter on them. No match is
made; Analyze later finds the brief stored and only runs the compare.

The work runs in the Taskiq worker (see api/runs.py), so reloading the API leaves a run
going. Besides the run itself, Redis holds the queue of chosen jobs, those already taken,
and the stop flag.

Clicking Process on another row while your run is going queues that job in the same
run, ahead of the rest, rather than being refused — a second run would only queue at
Ollama. A plain start while a chosen-jobs run is going widens it to every unread job.

Jobs are shared, so a posting read here is read for every account. `stop` ends the run
after the jobs in hand; what is left stays unread. Progress streams from
`GET /api/runs/enrichment/events`, from `run_started`, which carries the run.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response

from agents import analysis
from agents.analysis import AnalysisOutcome
from api.enrichment.models import EnrichmentRequest, EnrichmentRun
from api.runs import RunStore, RunWriter
from api.usage import store_usage
from config import broker as queue
from config.config import CONFIG
from config.errors import Invalid
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

BATCH_SIZE = CONFIG["processing"]["batch_size"]
PARALLEL_JOBS = CONFIG["processing"]["parallel_jobs"]

EXPIRED = "Your session expired mid-run. Process again — jobs already read keep their fields."


def _done(run: EnrichmentRun, usage: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "run_done", "status": run.status, "error": run.error,
        "enriched": run.enriched, "failed": run.failed, "remaining": run.remaining,
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None, "usage": usage,
    }  # fmt: skip


store = RunStore("enrichment", EnrichmentRun, _done)

# Starts in this process one at a time, so two quick clicks cannot both make a run.
_starting = asyncio.Lock()


async def start(
    token: str, account_id: str, request: EnrichmentRequest | None = None
) -> tuple[EnrichmentRun, bool]:
    """The run, and whether this call started it — False when yours was already going,
    in which case chosen jobs join its queue."""
    job_ids = list(dict.fromkeys(request.jobIds)) if request and request.jobIds else []
    async with _starting:
        run = await store.running(account_id, "an enrichment run is already in progress")
        if run is not None:
            if job_ids:
                await _queue(run, job_ids)
            elif run.mode == "chosen":
                run.mode = "all"
                await store.save(run, "mode")
            return run, False

        run = EnrichmentRun(
            id=uuid.uuid4().hex,
            status="running",
            mode="chosen" if job_ids else "all",
            jobIds=job_ids,
            total=len(job_ids),
            atOnce=PARALLEL_JOBS,
            startedAt=datetime.now(UTC),
        )
        if job_ids:
            await queue.redis.rpush(store.key(run.id, "queue"), *job_ids)
        await store.begin(run, account_id)
        await process.kiq(run.id, token)
        return run, True


async def _queue(run: EnrichmentRun, job_ids: list[str]) -> None:
    waiting = await queue.redis.lrange(store.key(run.id, "queue"), 0, -1)
    fresh = [
        job_id for job_id in job_ids
        if job_id not in waiting
        and not await queue.redis.sismember(store.key(run.id, "attempted"), job_id)
    ]  # fmt: skip
    if fresh:
        await queue.redis.rpush(store.key(run.id, "queue"), *fresh)
    if run.mode == "chosen":
        run.total = await queue.redis.hincrby(store.key(run.id, "run"), "total", len(fresh))
    await store.emit(run.id, {"type": "queued", "jobIds": fresh, "total": run.total})


async def stop(account_id: str) -> EnrichmentRun:
    """Ask your run to end after the jobs in hand. The run says `stopped` once it has."""
    current = await store.current()
    if current is None or current[1] != account_id or current[0].status != "running":
        raise Invalid("you have no enrichment run going")
    await queue.redis.set(store.key(current[0].id, "stopping"), "1")
    return current[0]


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    return await store.events(request, account_id, last_event_id)


# --- in the worker ----------------------------------------------------------------


@queue.broker.task(task_name="enrichment.process")
async def process(run_id: str, token: str) -> None:
    run = await store.claim(run_id)
    if run is not None:
        await _execute(run, token)


async def _stopping(run_id: str) -> bool:
    # Failed from outside too: the API gave up on this worker, so stop adding to the run.
    stopping = await queue.redis.exists(store.key(run_id, "stopping"))
    status = json.loads(await queue.redis.hget(store.key(run_id, "run"), "status") or '"running"')
    return bool(stopping) or status != "running"


async def _execute(run: EnrichmentRun, token: str) -> None:
    out = store.writer(run)
    client.set_token(token)
    out.emit({"type": "run_started", "run": run.model_dump(mode="json")})
    listing: deque[dict[str, Any]] = deque()
    attempted: set[str] = set()
    # A page with nothing new means the listing is done, for every worker.
    dry = False

    def finished(outcome: AnalysisOutcome) -> None:
        if outcome.error or any(not step.ok for step in outcome.steps.values()):
            run.failed += 1
        else:
            run.enriched += 1
        run.results.append(outcome)
        out.record(outcome)
        out.save("enriched", "failed")
        out.emit(
            {"type": "job_done", **outcome.model_dump(), "enriched": run.enriched,
             "failed": run.failed}
        )  # fmt: skip

    async def next_job() -> dict[str, Any] | None:
        nonlocal dry
        while (job_id := await queue.redis.lpop(store.key(run.id, "queue"))) is not None:
            if job_id not in attempted:
                return {"id": job_id}
        # A plain start from the API may have widened a chosen run.
        run.mode = json.loads(await queue.redis.hget(store.key(run.id, "run"), "mode") or '"all"')
        if run.mode != "all":
            return None
        while listing:
            job = listing.popleft()
            if job["id"] not in attempted:
                return job
        if dry:
            return None
        # A failed job stays unread and heads the listing again, so ask past those (server caps at 100).
        page = await client.unenriched_jobs(limit=min(BATCH_SIZE + run.failed, 100))
        fresh = [job for job in page["jobs"] if job["id"] not in attempted]
        # A failed job is still unread, so it is still in the server's count.
        run.total = len(run.results) + max(page["total"] - run.failed, 0)
        out.save("total")
        out.emit({"type": "progress", "total": run.total})
        listing.extend(fresh)
        dry = not fresh
        return listing.popleft() if listing else None

    taking = asyncio.Lock()

    async def worker() -> None:
        while not await _stopping(run.id):
            # One taker at a time, so two workers never fetch the same page twice.
            async with taking:
                job = await next_job()
                if job is None:
                    return
                attempted.add(job["id"])
                await queue.redis.sadd(store.key(run.id, "attempted"), job["id"])
            finished(await _enrich_one(job, out, run.id))

    async def drain() -> None:
        try:
            async with asyncio.TaskGroup() as workers:
                for _ in range(PARALLEL_JOBS):
                    workers.create_task(worker())
        except ExceptionGroup as group:
            raise group.exceptions[0] from None

    with track_usage() as usage:
        try:
            await client.use_run_token()
            while True:
                await drain()
                run.remaining = (await client.unenriched_jobs(limit=0))["total"]
                # A click that queued a job during that await still gets its turn.
                waiting = await queue.redis.llen(store.key(run.id, "queue"))
                if (waiting or run.mode == "all" and listing) and not await _stopping(run.id):
                    continue
                break
            run.status = "stopped" if await _stopping(run.id) else "done"
        except JobPilotApiError as error:
            run.status = "failed"
            run.error = EXPIRED if error.status == 401 else str(error)[:300]
            if error.status != 401:
                logger.error("enrichment run %s failed: %s", run.id, error)
        except Exception as error:  # a background task has no caller to raise to
            logger.exception("enrichment run %s failed", run.id)
            run.status = "failed"
            run.error = f"{type(error).__name__}: {error}"[:300]
        finally:
            run.finishedAt = datetime.now(UTC)
            logger.info(
                "enrichment run %s: %d read, tokens %s", run.id, run.enriched, usage.summary()
            )
            await out.finish(_done(run, usage.summary()), "remaining")
            await store_usage("enrichment", run.id, usage)


async def _enrich_one(
    job: dict[str, str], out: RunWriter[EnrichmentRun], run_id: str
) -> AnalysisOutcome:
    """One job; its failure is recorded, not raised — except a dead token, which would
    fail every later job the same way and so ends the run."""
    try:
        return await analysis.enrich(job["id"], on_event=out.emit, run_id=run_id)
    except JobPilotApiError as error:
        if error.status == 401:
            raise
        logger.error("enriching job %s failed: %s", job["id"], error)
        message = str(error)[:200]
    except Exception as error:  # one job's failure must not stop the rest
        logger.exception("enriching job %s failed", job["id"])
        message = f"{type(error).__name__}: {error}"[:200]
    return AnalysisOutcome(
        jobId=job["id"], title=job.get("title", ""), company=job.get("company", ""),
        error=message,
    )  # fmt: skip
