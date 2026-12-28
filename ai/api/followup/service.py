"""The Draft follow-ups button: one run of the follow-up agent over your overdue
applications, in the Taskiq worker like every other run (see api/runs.py). It stores
drafts and nothing else; sending, and saying a draft was sent, stay with the user."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import Request, Response

from agents import followup
from agents.followup import Outcome
from api.followup.models import FollowUpRun
from api.runs import RunStore
from api.usage import store_usage
from config import broker as queue
from config.errors import BadGateway, Invalid, Unauthorized, Upstream
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired mid-run. Run again: drafts already written are kept."


def _done(run: FollowUpRun, usage: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "run_done", "status": run.status, "error": run.error,
        "drafted": sum(result.outcome == "drafted" for result in run.results),
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None,
        "usage": usage,
    }  # fmt: skip


store = RunStore("followup", FollowUpRun, _done)

# As in discovery: without it two quick clicks both pass the "already running?" check.
_starting = asyncio.Lock()


async def start(token: str, account_id: str) -> tuple[FollowUpRun, bool]:
    """The run, and whether this call started it."""
    async with _starting:
        going = await store.running(account_id, "a follow-up run is already in progress")
        if going is not None:
            return going, False
        try:
            rows = followup.due((await client.get_tracker())["submitted"], datetime.now(UTC))
        except JobPilotApiError as error:
            if error.status == 401:
                raise Unauthorized(EXPIRED) from error
            raise Upstream(error.status, error.detail) from error
        except httpx.HTTPError as error:
            raise BadGateway(f"could not reach the API server: {error}") from error
        if not rows:
            raise Invalid("no application is due a follow-up")

        run = FollowUpRun(
            id=uuid.uuid4().hex, status="running", total=len(rows), startedAt=datetime.now(UTC)
        )
        await store.begin(run, account_id)
        await process.kiq(run.id, token, rows)
        return run, True


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    return await store.events(request, account_id, last_event_id)


@queue.broker.task(task_name="followup.process", ack_type="when_received")
async def process(run_id: str, token: str, rows: list[dict[str, Any]]) -> None:
    run = await store.claim(run_id)
    if run is not None:
        await _execute(run, token, rows)


async def _execute(run: FollowUpRun, token: str, rows: list[dict[str, Any]]) -> None:
    out = store.writer(run)
    client.set_token(token)
    out.emit({"type": "run_started", "run": run.model_dump(mode="json")})

    def decided(outcome: Outcome) -> None:
        run.results.append(outcome)
        out.record(outcome)
        out.emit({"type": "job_done", **outcome.model_dump()})

    with track_usage() as usage:
        try:
            await client.use_run_token()
            await followup.follow_up(rows, decided)
            run.status = "done"
        except Exception as error:  # a background task has no caller to raise to
            expired = isinstance(error, JobPilotApiError) and error.status == 401
            if not expired:
                logger.exception("follow-up run %s failed", run.id)
            run.status = "failed"
            run.error = EXPIRED if expired else f"{type(error).__name__}: {error}"[:300]
        finally:
            await store_usage("followup", run.id, usage)
            run.finishedAt = datetime.now(UTC)
            await out.finish(_done(run, usage.summary()))
