"""Read unread postings into their fields — the Process buttons on Unprocessed and
Search:

    curl -X POST http://127.0.0.1:8001/api/runs/enrichment/start -H "Authorization: Bearer <token>"

With no body the run takes every unread job, until none is left or you stop it. With
`{"jobIds": [...]}` it takes only those, in order. Either way, `PARALLEL_JOBS` jobs side by
side: each is one BRIEF call, and its tech stack, experience, salary, work mode, job
type and deadline are written to the job so Search can filter on them. No match is
made; Analyze later finds the brief stored and only runs the compare.

The work runs in the Taskiq worker, not in this API process, so reloading the API leaves
a run going:

    cd ai && .venv/bin/taskiq worker config.broker:broker api.enrichment.service --workers 1

Both processes share the run through Redis: its fields, the queue of chosen jobs, the
stop flag and its progress. A run whose worker stops heartbeating is marked failed.

Clicking Process on another row while your run is going queues that job in the same
run, ahead of the rest, rather than being refused — a second run would only queue at
Ollama. A plain start while a chosen-jobs run is going widens it to every unread job.

Jobs are shared, so a posting read here is read for every account. `stop` ends the run
after the jobs in hand; what is left stays unread. Progress streams from
`GET /api/runs/enrichment/events`, from `run_started`, which carries the run.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response, status

from agents import analysis
from agents.analysis import AnalysisOutcome
from api.enrichment.models import EnrichmentRequest, EnrichmentRun
from api.events import RedisEventLog, stamped, stream_redis_log
from api.usage import store_usage
from config import broker as queue
from config.config import CONFIG
from config.errors import Conflict, Invalid
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

BATCH_SIZE = CONFIG["processing"]["batch_size"]
PARALLEL_JOBS = CONFIG["processing"]["parallel_jobs"]
HEARTBEAT_SECONDS = CONFIG["queue"]["heartbeat_seconds"]
DEAD_AFTER_SECONDS = CONFIG["queue"]["dead_after_seconds"]
KEEP_FINISHED_SECONDS = CONFIG["queue"]["keep_finished_hours"] * 3600

EXPIRED = "Your session expired mid-run. Process again — jobs already read keep their fields."
NO_WORKER = (
    "The processing worker stopped, or was never started. Start it with "
    "`cd ai && .venv/bin/taskiq worker config.broker:broker api.enrichment.service "
    "--workers 1`, then Process again — jobs already read keep their fields."
)

CURRENT = "jobpilot:enrichment:current"


def _key(run_id: str, name: str) -> str:
    return f"jobpilot:enrichment:{run_id}:{name}"


async def _load(run_id: str) -> EnrichmentRun | None:
    fields = await queue.redis.hgetall(_key(run_id, "run"))
    if not fields:
        return None
    results = await queue.redis.lrange(_key(run_id, "results"), 0, -1)
    return EnrichmentRun.model_validate(
        {**{name: json.loads(value) for name, value in fields.items()},
         "results": [json.loads(result) for result in results]}
    )  # fmt: skip


async def _save(run: EnrichmentRun, *names: str) -> None:
    dumped = run.model_dump(mode="json", exclude={"results"})
    fields = {name: json.dumps(dumped[name]) for name in names or dumped}
    await queue.redis.hset(_key(run.id, "run"), mapping=fields)


async def _emit(run_id: str, event: dict[str, Any]) -> None:
    await queue.redis.rpush(_key(run_id, "events"), json.dumps(stamped(event), default=str))


async def _finish(run: EnrichmentRun) -> None:
    """Keep a finished run around for a day, then let Redis drop it."""
    for name in ("run", "results", "events", "owner", "queue", "attempted", "stopping"):
        await queue.redis.expire(_key(run.id, name), KEEP_FINISHED_SECONDS)


async def _current() -> tuple[EnrichmentRun, str | None] | None:
    """The latest run and its owner. A running one nobody has heartbeated for is failed
    here, since its worker is gone and nothing else would ever end it."""
    run_id = await queue.redis.get(CURRENT)
    run = await _load(run_id) if run_id else None
    if run is None:
        return None
    owner = await queue.redis.get(_key(run.id, "owner"))
    age = (datetime.now(UTC) - run.startedAt).total_seconds()
    alive = await queue.redis.exists(_key(run.id, "alive"))
    if run.status == "running" and not alive and age > DEAD_AFTER_SECONDS:
        run.status, run.error, run.finishedAt = "failed", NO_WORKER, datetime.now(UTC)
        await _save(run, "status", "error", "finishedAt")
        await _emit(
            run.id,
            {"type": "run_done", "status": run.status, "error": run.error,
             "enriched": run.enriched, "failed": run.failed, "remaining": run.remaining,
             "finishedAt": run.finishedAt.isoformat(), "usage": None},
        )  # fmt: skip
        await _finish(run)
        logger.error("enrichment run %s: no worker heartbeat, marked failed", run.id)
    return run, owner


# Starts in this process one at a time, so two quick clicks cannot both make a run.
_starting = asyncio.Lock()


async def start(
    token: str, account_id: str, request: EnrichmentRequest | None = None
) -> tuple[EnrichmentRun, bool]:
    """The run, and whether this call started it — False when yours was already going,
    in which case chosen jobs join its queue."""
    job_ids = list(dict.fromkeys(request.jobIds)) if request and request.jobIds else []
    async with _starting:
        current = await _current()
        if current is not None and current[0].status == "running":
            run, owner = current
            if owner != account_id:
                raise Conflict("an enrichment run is already in progress")
            if job_ids:
                waiting = await queue.redis.lrange(_key(run.id, "queue"), 0, -1)
                fresh = [
                    job_id for job_id in job_ids
                    if job_id not in waiting
                    and not await queue.redis.sismember(_key(run.id, "attempted"), job_id)
                ]  # fmt: skip
                if fresh:
                    await queue.redis.rpush(_key(run.id, "queue"), *fresh)
                if run.mode == "chosen":
                    run.total = await queue.redis.hincrby(_key(run.id, "run"), "total", len(fresh))
                await _emit(run.id, {"type": "queued", "jobIds": fresh, "total": run.total})
            elif run.mode == "chosen":
                run.mode = "all"
                await _save(run, "mode")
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
        await _save(run)
        await queue.redis.set(_key(run.id, "owner"), account_id)
        if job_ids:
            await queue.redis.rpush(_key(run.id, "queue"), *job_ids)
        await queue.redis.set(CURRENT, run.id)
        await process.kiq(run.id, token)
        return run, True


async def stop(account_id: str) -> EnrichmentRun:
    """Ask your run to end after the jobs in hand. The run says `stopped` once it has."""
    current = await _current()
    if current is None or current[1] != account_id or current[0].status != "running":
        raise Invalid("you have no enrichment run going")
    await queue.redis.set(_key(current[0].id, "stopping"), "1")
    return current[0]


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    current = await _current()
    if current is None or current[1] != account_id:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    run_id = current[0].id

    async def is_current() -> bool:
        return await queue.redis.get(CURRENT) == run_id

    return stream_redis_log(request, _key(run_id, "events"), last_event_id, is_current)


# --- in the worker ----------------------------------------------------------------


@queue.broker.task(task_name="enrichment.process")
async def process(run_id: str, token: str) -> None:
    """One run, from start to `run_done`. A task for a run that is no longer current or
    running (replaced, or already failed for want of a worker) does nothing."""
    run = await _load(run_id)
    if run is None or run.status != "running" or await queue.redis.get(CURRENT) != run_id:
        logger.info("enrichment run %s is not the one to run; skipped", run_id)
        return
    await _execute(run, token)


async def _heartbeat(run_id: str) -> None:
    while True:
        await queue.redis.set(_key(run_id, "alive"), "1", ex=DEAD_AFTER_SECONDS)
        await asyncio.sleep(HEARTBEAT_SECONDS)


async def _stopping(run_id: str) -> bool:
    # Failed from outside too: the API gave up on this worker, so stop adding to the run.
    stopping = await queue.redis.exists(_key(run_id, "stopping"))
    return (
        bool(stopping)
        or json.loads(await queue.redis.hget(_key(run_id, "run"), "status") or '"running"')
        != "running"
    )


async def _execute(run: EnrichmentRun, token: str) -> None:
    heartbeat = asyncio.create_task(_heartbeat(run.id))
    log = RedisEventLog(_key(run.id, "events"))
    client.set_token(token)
    log.emit({"type": "run_started", "run": run.model_dump(mode="json")})
    listing: deque[dict[str, Any]] = deque()
    attempted: set[str] = set()
    # A page with nothing new means the listing is done, for every worker.
    dry = False

    async def finished(outcome: AnalysisOutcome) -> None:
        if outcome.error or any(not step.ok for step in outcome.steps.values()):
            run.failed += 1
        else:
            run.enriched += 1
        run.results.append(outcome)
        await queue.redis.rpush(_key(run.id, "results"), outcome.model_dump_json())
        await _save(run, "enriched", "failed")
        log.emit(
            {"type": "job_done", **outcome.model_dump(), "enriched": run.enriched,
             "failed": run.failed}
        )  # fmt: skip

    async def next_job() -> dict[str, Any] | None:
        nonlocal dry
        while (job_id := await queue.redis.lpop(_key(run.id, "queue"))) is not None:
            if job_id not in attempted:
                return {"id": job_id}
        # A plain start from the API may have widened a chosen run.
        run.mode = json.loads(await queue.redis.hget(_key(run.id, "run"), "mode") or '"all"')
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
        await _save(run, "total")
        log.emit({"type": "progress", "total": run.total})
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
                await queue.redis.sadd(_key(run.id, "attempted"), job["id"])
            await finished(await _enrich_one(job, log, run.id))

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
                waiting = await queue.redis.llen(_key(run.id, "queue"))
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
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat
            await _save(run, "status", "error", "remaining", "finishedAt")
            log.emit(
                {"type": "run_done", "status": run.status, "error": run.error,
                 "enriched": run.enriched, "failed": run.failed, "remaining": run.remaining,
                 "finishedAt": run.finishedAt.isoformat(), "usage": usage.summary()}
            )  # fmt: skip
            await log.close()
            await _finish(run)
            await store_usage("enrichment", run.id, usage)


async def _enrich_one(job: dict[str, str], log: RedisEventLog, run_id: str) -> AnalysisOutcome:
    """One job; its failure is recorded, not raised — except a dead token, which would
    fail every later job the same way and so ends the run."""
    try:
        return await analysis.enrich(job["id"], on_event=log.emit, run_id=run_id)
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
