"""Read unread postings into their fields — the Process buttons on Unprocessed and
Search:

    curl -X POST http://127.0.0.1:8001/api/runs/enrichment/start -H "Authorization: Bearer <token>"

With no body the run takes every unread job, until none is left or you stop it. With
`{"jobIds": [...]}` it takes only those, in order. Either way, `AT_ONCE` jobs side by
side: each is one BRIEF call, and its tech stack, experience, salary, work mode, job
type and deadline are written to the job so Search can filter on them. No match is
made; Analyze later finds the brief stored and only runs the compare.

Clicking Process on another row while your run is going queues that job in the same
run, ahead of the rest, rather than being refused — a second run would only queue at
Ollama. A plain start while a chosen-jobs run is going widens it to every unread job.

Jobs are shared, so a posting read here is read for every account. `stop` ends the run
after the jobs in hand; what is left stays unread. Progress streams from
`GET /api/runs/enrichment/events`, from `run_started`, which carries the run.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response, status

from agents import analysis
from agents.analysis import AnalysisOutcome
from api.enrichment.models import EnrichmentRequest, EnrichmentRun
from api.events import EventLog
from api.usage import store_usage
from config.errors import Conflict, Invalid
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

# Jobs fetched per page; the next page is fetched once these are taken.
BATCH = 10
# Jobs read side by side. Match OLLAMA_NUM_PARALLEL: past it, calls only queue at Ollama.
AT_ONCE = 2

EXPIRED = "Your session expired mid-run. Process again — jobs already read keep their fields."


class _Slot:
    """The one run, in memory. Each job's fields are written as it is read, so a restart
    here loses only the progress view."""

    def __init__(self) -> None:
        self.run: EnrichmentRun | None = None
        self.owner: str | None = None
        self.task: asyncio.Task[None] | None = None
        self.log = EventLog()
        self.stopping = False
        # Jobs asked for by id, taken before anything from the server's listing.
        self.queue: deque[str] = deque()
        self.attempted: set[str] = set()


_slot = _Slot()


def start(
    token: str, account_id: str, request: EnrichmentRequest | None = None
) -> tuple[EnrichmentRun, bool]:
    """The run, and whether this call started it — False when yours was already going,
    in which case chosen jobs join its queue."""
    job_ids = list(dict.fromkeys(request.jobIds)) if request and request.jobIds else []
    run = _slot.run
    if run is not None and run.status == "running":
        if _slot.owner != account_id:
            raise Conflict("an enrichment run is already in progress")
        if job_ids:
            fresh = [i for i in job_ids if i not in _slot.attempted and i not in _slot.queue]
            _slot.queue.extend(fresh)
            if run.mode == "chosen":
                run.total += len(fresh)
            _slot.log.emit({"type": "queued", "jobIds": fresh, "total": run.total})
        elif run.mode == "chosen":
            run.mode = "all"
        return run, False

    run = EnrichmentRun(
        id=uuid.uuid4().hex,
        status="running",
        mode="chosen" if job_ids else "all",
        jobIds=job_ids,
        total=len(job_ids),
        startedAt=datetime.now(UTC),
    )
    _slot.run, _slot.owner, _slot.log = run, account_id, EventLog()
    _slot.stopping, _slot.queue, _slot.attempted = False, deque(job_ids), set()
    _slot.task = asyncio.create_task(_execute(run, token, _slot.log))
    return run, True


def stop(account_id: str) -> EnrichmentRun:
    """Ask your run to end after the job in hand. The run says `stopped` once it has."""
    if _slot.run is None or _slot.owner != account_id or _slot.run.status != "running":
        raise Invalid("you have no enrichment run going")
    _slot.stopping = True
    return _slot.run


def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    if _slot.run is None or _slot.owner != account_id:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    run = _slot.run
    return _slot.log.stream(request, last_event_id, lambda: _slot.run is run)


async def _execute(run: EnrichmentRun, token: str, log: EventLog) -> None:
    client.set_token(token)
    log.emit({"type": "run_started", "run": run.model_dump(mode="json")})
    listing: deque[dict[str, Any]] = deque()
    # A page with nothing new means the listing is done, for every worker.
    dry = False

    def finished(outcome: AnalysisOutcome) -> None:
        if outcome.error or any(not step.ok for step in outcome.steps.values()):
            run.failed += 1
        else:
            run.enriched += 1
        run.results.append(outcome)
        log.emit(
            {"type": "job_done", **outcome.model_dump(), "enriched": run.enriched,
             "failed": run.failed}
        )  # fmt: skip

    async def next_job() -> dict[str, Any] | None:
        nonlocal dry
        while _slot.queue:
            job_id = _slot.queue.popleft()
            if job_id not in _slot.attempted:
                return {"id": job_id}
        if run.mode != "all":
            return None
        while listing:
            job = listing.popleft()
            if job["id"] not in _slot.attempted:
                return job
        if dry:
            return None
        # A failed job stays unread and heads the listing again, so ask past those (server caps at 100).
        page = await client.unenriched_jobs(limit=min(BATCH + run.failed, 100))
        fresh = [job for job in page["jobs"] if job["id"] not in _slot.attempted]
        # A failed job is still unread, so it is still in the server's count.
        run.total = len(run.results) + max(page["total"] - run.failed, 0)
        log.emit({"type": "progress", "total": run.total})
        listing.extend(fresh)
        dry = not fresh
        return listing.popleft() if listing else None

    taking = asyncio.Lock()

    async def worker() -> None:
        while not _slot.stopping:
            # One taker at a time, so two workers never fetch the same page twice.
            async with taking:
                job = await next_job()
                if job is None:
                    return
                _slot.attempted.add(job["id"])
            finished(await _enrich_one(job, log, run.id))

    async def drain() -> None:
        try:
            async with asyncio.TaskGroup() as workers:
                for _ in range(AT_ONCE):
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
                if (_slot.queue or run.mode == "all" and listing) and not _slot.stopping:
                    continue
                break
            run.status = "stopped" if _slot.stopping else "done"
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
            log.emit(
                {"type": "run_done", "status": run.status, "error": run.error,
                 "enriched": run.enriched, "failed": run.failed, "remaining": run.remaining,
                 "finishedAt": run.finishedAt.isoformat(), "usage": usage.summary()}
            )  # fmt: skip
            await store_usage("enrichment", run.id, usage)


async def _enrich_one(job: dict[str, str], log: EventLog, run_id: str) -> AnalysisOutcome:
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
