"""Score every job you have no match for — the header's Refresh, or by hand:

    curl -X POST http://127.0.0.1:8001/api/runs/scoring/start -H "Authorization: Bearer <token>"

A background run on the match model (`MATCH_LLM_*` in `.env`, a local one if set),
one job at a time. It scores only jobs inside your saved Search targets — the catalogue
is shared, and a posting for someone else's role is not yours to pay for — and at most
`SCORING_MAX_JOBS` of them, newest first. The rest are left for the next run, not
dropped: the run reports how many remain. Jobs you already have a match for are never
touched, so keyword selections survive. Progress streams from `GET /api/runs/scoring/events`, from
`run_started`, which carries the run.

Starting while your run is going returns that run rather than a second one: Refresh
clicked twice means "show me the progress". Another account gets a 409.

The work runs in the Taskiq worker (see api/runs.py), so reloading the API leaves a run
going.
"""

from __future__ import annotations

import asyncio
import logging
import os
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response

from agents import matching
from api.runs import RunStore, RunWriter
from api.scoring.models import ScoringResult, ScoringRun
from api.usage import store_usage
from config import broker as queue
from config.config import CONFIG
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

BATCH = CONFIG["scoring"]["batch_size"]
# How many jobs one run scores. A run is a bounded spend: the catalogue grows with
# every discovery, and "until none are left" grew with it.
MAX_JOBS = int(os.environ.get("SCORING_MAX_JOBS", "50"))

EXPIRED = "Your session expired mid-run. Refresh again — jobs already scored keep their match."


def _done(run: ScoringRun, usage: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "run_done", "status": run.status, "error": run.error,
        "scored": run.scored, "failed": run.failed, "remaining": run.remaining,
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None, "usage": usage,
    }  # fmt: skip


store = RunStore("scoring", ScoringRun, _done)

# The "already running?" check and the claim are split by awaits, so without this two
# quick clicks both pass the check and start two runs.
_starting = asyncio.Lock()


async def start(token: str, account_id: str) -> tuple[ScoringRun, bool]:
    """The run, and whether this call started it — False when yours was already going."""
    async with _starting:
        going = await store.running(account_id, "a scoring run is already in progress")
        if going is not None:
            return going, False
        run = ScoringRun(id=uuid.uuid4().hex, status="running", startedAt=datetime.now(UTC))
        await store.begin(run, account_id)
        await process.kiq(run.id, token)
        return run, True


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    return await store.events(request, account_id, last_event_id)


# --- in the worker ----------------------------------------------------------------


@queue.broker.task(task_name="scoring.process", ack_type="when_received")
async def process(run_id: str, token: str) -> None:
    run = await store.claim(run_id)
    if run is not None:
        await _execute(run, token)


async def _execute(run: ScoringRun, token: str) -> None:
    out = store.writer(run)
    client.set_token(token)
    out.emit({"type": "run_started", "run": run.model_dump(mode="json")})
    # A job that failed stays unscored and would come back in every batch.
    attempted: set[str] = set()
    with track_usage() as usage:
        try:
            await client.use_run_token()
            while len(attempted) < MAX_JOBS:
                batch = [
                    job
                    for job in await client.list_unscored_jobs(limit=BATCH, relevant=True)
                    if job["id"] not in attempted
                ]
                if not batch:
                    break
                for job in batch[: MAX_JOBS - len(attempted)]:
                    attempted.add(job["id"])
                    result = await _score_one(job, out, run.id)
                    if result.error is None:
                        run.scored += 1
                    else:
                        run.failed += 1
                    run.results.append(result)
                    out.record(result)
                    out.save("scored", "failed")
                    out.emit(
                        {"type": "job_done", **result.model_dump(), "scored": run.scored,
                         "failed": run.failed}
                    )  # fmt: skip
            # What the cap left for next time — and anything that failed, which is
            # still unscored and will be tried again then.
            run.remaining = (await client.unscored_jobs(limit=0, relevant=True))["total"]
            run.status = "done"
        except JobPilotApiError as error:
            run.status = "failed"
            run.error = EXPIRED if error.status == 401 else str(error)[:300]
            if error.status != 401:
                logger.error("scoring run %s failed: %s", run.id, error)
        except Exception as error:  # a background task has no caller to raise to
            logger.exception("scoring run %s failed", run.id)
            run.status = "failed"
            run.error = f"{type(error).__name__}: {error}"[:300]
        finally:
            run.finishedAt = datetime.now(UTC)
            logger.info("scoring run %s: %d jobs, tokens %s", run.id, run.scored, usage.summary())
            await out.finish(_done(run, usage.summary()), "remaining")
            await store_usage("scoring", run.id, usage)


async def _score_one(job: dict[str, str], out: RunWriter[ScoringRun], run_id: str) -> ScoringResult:
    """One job; its failure is recorded, not raised — except a dead token, which would
    fail every later job the same way and so ends the run."""
    title = job.get("title", "")
    out.emit({"type": "job_started", "jobId": job["id"], "title": title})
    try:
        match = await matching.rectify(job["id"], run_id=run_id)
    except JobPilotApiError as error:
        if error.status == 401:
            raise
        logger.error("scoring job %s failed: %s", job["id"], error)
        return ScoringResult(jobId=job["id"], title=title, error=str(error)[:200])
    except Exception as error:  # one job's failure must not stop the rest
        logger.exception("scoring job %s failed", job["id"])
        return ScoringResult(
            jobId=job["id"], title=title, error=f"{type(error).__name__}: {error}"[:200]
        )
    return ScoringResult(jobId=job["id"], title=title, score=match.get("score"))
