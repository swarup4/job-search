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
import hashlib
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import Request, Response

from agents import discovery as job_search
from agents.discovery import Search
from api.discovery.models import CompanyResult, DirectoryCheck, DiscoveryRun
from api.runs import RunStore, RunWriter
from api.usage import store_usage
from config import broker as queue
from config.config import CONFIG
from config.errors import BadGateway, Invalid, Unauthorized, Upstream
from config.llm import track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError
from sources import directory
from sources import run as scrape
from sources.base import Filters

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired mid-run. Run again — jobs already stored are skipped."
# New jobs an agent run looks for when the user names no limit: it needs one to stop at.
AGENT_GOAL = 10
OPEN = CONFIG["discovery"]["open_search"]


def _done(run: DiscoveryRun, usage: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "type": "run_done", "status": run.status, "error": run.error,
        "finishedAt": run.finishedAt.isoformat() if run.finishedAt else None,
        "limit": run.limit, "new": sum(result.new for result in run.results),
        "stopReason": run.stopReason, "usage": usage,
    }  # fmt: skip


store = RunStore("discovery", DiscoveryRun, _done)


# The "already running?" check and the claim are split by awaits, so without this two
# quick clicks both pass the check and start two runs.
_starting = asyncio.Lock()


async def start(
    token: str,
    account_id: str,
    limit: int | None,
    agent: bool = False,
    open_search: bool = False,
) -> tuple[DiscoveryRun, bool]:
    """The run, and whether this call started it — False when yours was already going."""
    async with _starting:
        return await _start(token, account_id, limit, agent, open_search)


async def _start(
    token: str, account_id: str, limit: int | None, agent: bool, open_search: bool
) -> tuple[DiscoveryRun, bool]:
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
        limit=limit or (AGENT_GOAL if agent else None),
        agent=agent,
        openSearch=open_search,
        filters=filters,
        startedAt=datetime.now(UTC),
    )
    await store.begin(run, account_id)
    await process.kiq(run.id, token, sources)
    return run, True


async def events(request: Request, account_id: str, last_event_id: str | None) -> Response:
    return await store.events(request, account_id, last_event_id)


# --- in the worker ----------------------------------------------------------------


@queue.broker.task(task_name="discovery.process", ack_type="when_received")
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

    def searching(search: Search) -> None:
        run.searches.append(search)
        run.companies = len(sources) * len(run.searches)
        out.save("companies", "searches")
        out.emit(
            {"type": "search_started", "companies": run.companies,
             "searches": [each.model_dump() for each in run.searches]}
        )  # fmt: skip

    usage: dict[str, Any] | None = None
    try:
        await client.use_run_token()
        if run.agent:
            with track_usage() as tracked:
                try:
                    run.stopReason = await job_search.search_until(
                        run.limit or AGENT_GOAL, sources, run.filters, record, searching
                    )
                finally:
                    usage = tracked.summary()
                    await store_usage("discovery", run.id, tracked)
        else:
            await scrape.run_all(sources, run.filters, on_result=record, limit=run.limit)
        if run.openSearch:
            await _open_search(run, out, record)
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
        await out.finish(_done(run, usage), "searches", "stopReason")


async def _open_search(
    run: DiscoveryRun,
    out: RunWriter[DiscoveryRun],
    record: Callable[[str, dict[str, Any]], None],
) -> None:
    """The companies outside the list, after it and with the same Search targets, for what is
    left of the run's limit and never more than `max_new` jobs."""
    left = OPEN["max_new"]
    if run.limit is not None:
        left = min(left, run.limit - sum(result.new for result in run.results))
    if left <= 0:
        return

    def tell() -> None:
        out.save("companies", "openCompanies", "directory")
        out.emit(
            {"type": "open_search", "companies": run.companies,
             "openCompanies": run.openCompanies,
             "directory": run.directory.model_dump() if run.directory else None}
        )  # fmt: skip

    await _refresh_directory(run, tell)
    companies = await client.list_directory(OPEN["companies_per_run"])
    run.openCompanies = len(companies)
    run.companies += len(companies)
    tell()
    await scrape.run_all(
        companies, run.filters, on_result=record, limit=left, expire=False,
        at_once=OPEN["companies_at_once"],
    )  # fmt: skip


async def _refresh_directory(run: DiscoveryRun, tell: Callable[[], None]) -> None:
    """Look for companies again once a month, and at once when the wanted places change: the
    directory holds only those hiring there. A failure leaves the companies already found."""
    places = "|".join(sorted({*run.filters.locations, *run.filters.countries})).casefold()
    recent = f"jobpilot:directory:{hashlib.sha256(places.encode()).hexdigest()[:16]}"
    if await queue.redis.exists(recent):
        return
    check = run.directory = DirectoryCheck()
    tell()

    def progress(checked: int, total: int, added: int) -> None:
        check.checked, check.total, check.added = checked, total, added
        tell()

    try:
        await directory.build(await client.list_career_sources(), run.filters, progress)
    except JobPilotApiError:
        # A dead token ends the run, not just this part of it.
        raise
    except Exception as error:
        logger.exception("the directory could not be refreshed")
        check.error = f"{type(error).__name__}: {error}"[:300]
    else:
        await queue.redis.set(recent, "1", ex=OPEN["refresh_days"] * 24 * 3600)
