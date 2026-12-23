"""The dashboard's way to start a scrape, as whoever is signed in.

`start` begins one (or hands back yours, if going) and `events` streams it — every
company as it finishes, from `run_started`, which carries the run. The JWT arrives on
the request and is handed to the client with `set_token` for that run only; nothing
keeps it past the run. One run at a time, because two overlapping runs would race
each other's duplicate checks and write the same postings twice.

The scrape itself runs in the Taskiq worker (see api/runs.py), so reloading the API
leaves it going.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import Request, Response

from api.discovery.models import CompanyResult, DiscoveryRun
from api.runs import RunStore
from config import broker as queue
from config.errors import BadGateway, Invalid, Unauthorized, Upstream
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError
from sources import run as scrape
from sources.base import Filters

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired mid-run. Run again — jobs already stored are skipped."


def _done(run: DiscoveryRun, usage: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "run_done", "status": run.status, "error": run.error,
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None,
        "limit": run.limit, "new": sum(result.new for result in run.results),
    }  # fmt: skip


store = RunStore("discovery", DiscoveryRun, _done)


# The "already running?" check and the claim are split by awaits, so without this two
# quick clicks both pass the check and start two runs.
_starting = asyncio.Lock()


async def start(token: str, account_id: str, limit: int | None) -> tuple[DiscoveryRun, bool]:
    """The run, and whether this call started it — False when yours was already going."""
    async with _starting:
        return await _start(token, account_id, limit)


async def _start(token: str, account_id: str, limit: int | None) -> tuple[DiscoveryRun, bool]:
    going = await store.running(account_id, "a discovery run is already in progress")
    if going is not None:
        return going, False

    try:
        sources = await client.list_career_sources(enabled=True)
        filters = Filters.from_preferences(await client.get_preferences())
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
    except httpx.HTTPError as error:
        raise BadGateway(f"could not reach the API server: {error}") from error
    if not sources:
        raise Invalid("no enabled career sources — seed them with server/seed_career_sources.py")

    run = DiscoveryRun(
        id=uuid.uuid4().hex,
        status="running",
        companies=len(sources),
        limit=limit,
        filters=filters,
        startedAt=datetime.now(UTC),
    )
    await store.begin(run, account_id)
    await process.kiq(run.id, token, sources)
    return run, True


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    return await store.events(request, account_id, last_event_id)


# --- in the worker ----------------------------------------------------------------


@queue.broker.task(task_name="discovery.process")
async def process(run_id: str, token: str, sources: list[dict[str, Any]]) -> None:
    run = await store.claim(run_id)
    if run is not None:
        await _execute(run, token, sources)


async def _execute(run: DiscoveryRun, token: str, sources: list[dict[str, Any]]) -> None:
    out = store.writer(run)
    client.set_token(token)
    out.emit({"type": "run_started", "run": run.model_dump(mode="json")})

    def record(name: str, result: dict[str, Any]) -> None:
        company = CompanyResult(name=name, **result)
        run.results.append(company)
        out.record(company)
        out.emit({"type": "company_done", **company.model_dump(), "done": len(run.results)})

    try:
        await client.use_run_token()
        await scrape.run_all(sources, run.filters, on_result=record, limit=run.limit)
        run.status = "done"
    except JobPilotApiError as error:
        run.status = "failed"
        run.error = EXPIRED if error.status == 401 else str(error)[:300]
        if error.status != 401:
            logger.error("discovery run %s failed: %s", run.id, error)
    except Exception as error:  # a background task has no caller to raise to
        logger.exception("discovery run %s failed", run.id)
        run.status = "failed"
        run.error = f"{type(error).__name__}: {error}"[:300]
    finally:
        run.finishedAt = datetime.now(UTC)
        await out.finish(_done(run, None))
