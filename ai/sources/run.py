"""One scrape over every enabled career source, reported per company.

Whoever calls `run_all()` must have called `client.set_token()` first: the registry
is read and the jobs are written as the signed-in user, and this tier has nothing
to sign in with.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from config.config import CONFIG
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError
from sources import (
    atlassian,
    avature,
    beesite,
    greenhouse,
    lever,
    oracle,
    sitemap,
    successfactors,
    workday,
    zwayam,
)
from sources.base import Filters, Harvest, ingest
from sources.expiry import sweep
from sources.http import Fetcher, RobotsDisallowed

logger = logging.getLogger(__name__)

# The last argument is how many new postings the run can still take (None: no limit),
# so an adapter can stop fetching details once the run has what it asked for.
Adapter = Callable[
    [dict[str, Any], Fetcher, Callable[[str], Awaitable[bool]], Filters, int | None],
    Awaitable[Harvest],
]

ADAPTERS: dict[str, Adapter] = {
    "workday": workday.fetch,
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "oracle": oracle.fetch,
    "sitemap": sitemap.fetch,
    "successfactors": successfactors.fetch,
    "zwayam": zwayam.fetch,
    "avature": avature.fetch,
    "beesite": beesite.fetch,
    "atlassian": atlassian.fetch,
}

COMPANIES_AT_ONCE = CONFIG["discovery"]["companies_at_once"]


class Budget:
    """How many more new jobs this run may store, shared by every company in it. `None`
    is no limit. Companies run a few at once, so one checks it before each write."""

    def __init__(self, limit: int | None) -> None:
        self.left = limit

    @property
    def spent(self) -> bool:
        return self.left is not None and self.left <= 0

    def use(self) -> None:
        if self.left is not None:
            self.left -= 1


class BoardError(Exception):
    """A board that gave nothing to read. `blocked` is robots.txt saying no, which is an
    answer rather than a failure."""

    def __init__(self, message: str, blocked: bool = False) -> None:
        super().__init__(message)
        self.blocked = blocked


async def pull(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None,
) -> Harvest:
    """One company's board through its adapter. Writes nothing."""
    try:
        return await ADAPTERS[source["platform"]](source, http, is_stored, filters, limit)
    except RobotsDisallowed as refused:
        if http.robots_unread(refused.url):
            raise BoardError(f"robots.txt could not be read for {refused.url}") from refused
        raise BoardError(str(refused), blocked=True) from refused
    except JobPilotApiError:
        # The stored-check is a call to the server, so a dead token surfaces here
        # first. That ends the run, not just this company.
        raise
    except (httpx.HTTPError, LookupError, ValueError) as error:
        raise BoardError(f"{type(error).__name__}: {error}"[:300]) from error


async def run_source(
    source: dict[str, Any], http: Fetcher, filters: Filters, budget: Budget | None = None
) -> dict[str, Any]:
    budget = budget or Budget(None)
    result: dict[str, Any] = {"fetched": 0, "matched": 0, "new": 0, "duplicate": 0, "failed": 0}
    if budget.spent:
        return {**result, "skipped": True}
    try:
        harvest = await pull(source, http, client.description_stored, filters, budget.left)
    except BoardError as failure:
        blocked = {"blocked": True} if failure.blocked else {}
        return {**result, **blocked, "error": str(failure)}

    result.update(
        fetched=harvest.fetched,
        matched=harvest.known + len(harvest.postings),
        duplicate=harvest.known,
        failed=harvest.failed,
        bySkill=harvest.bySkill,
    )
    if harvest.otherTitles:
        result["otherTitles"] = harvest.otherTitles
    for posting in harvest.postings:
        # Another company may have taken the last of the limit while this one fetched.
        if budget.spent:
            break
        try:
            new = await ingest(posting, open_search=source.get("directory", False))
        except JobPilotApiError as error:
            # No token fails every write the same way; that is the run's problem,
            # not this posting's.
            if error.status == 401:
                raise
            result["failed"] += 1
            result["error"] = str(error)[:300]
            continue
        result["new" if new else "duplicate"] += 1
        if new:
            budget.use()
    return result


async def run_all(
    sources: list[dict[str, Any]] | None = None,
    filters: Filters | None = None,
    on_result: Callable[[str, dict[str, Any]], None] | None = None,
    limit: int | None = None,
    expire: bool = True,
    at_once: int | None = None,
) -> list[tuple[str, dict[str, Any]]]:
    """`sources` defaults to every enabled one, `filters` to the account's saved
    Search targets. `on_result` hears each company as it finishes, which is how a
    caller shows progress on a run that takes minutes. `limit` stops the run once that
    many new jobs are stored; companies not reached by then are reported skipped.
    `expire` runs the expiry sweep after it; one run of several searches needs it once."""
    if sources is None:
        sources = await client.list_career_sources(enabled=True)
    if filters is None:
        filters = Filters.from_preferences(await client.get_preferences())
    slots = asyncio.Semaphore(at_once or COMPANIES_AT_ONCE)
    budget = Budget(limit)

    async with Fetcher() as http:

        async def one(source: dict[str, Any]) -> tuple[str, dict[str, Any]]:
            async with slots:
                result = await run_source(source, http, filters, budget)
            # A skipped company was not scraped; it keeps the result of its last real run.
            if not result.get("skipped"):
                stored = {key: value for key, value in result.items() if key != "otherTitles"}
                await client.record_source_result(source["id"], stored)
            if on_result is not None:
                on_result(source["name"], result)
            return source["name"], result

        results = await asyncio.gather(*(one(source) for source in sources))
        if not expire:
            return results
        # After the run, on the same fetcher, so its per-host limits and robots cache hold.
        try:
            swept = await sweep(http)
        except Exception:
            # The companies are scraped and recorded; a sweep that fails must not turn
            # that into a failed run. Tomorrow's run sweeps again.
            logger.exception("expiry sweep failed")
        else:
            logger.info(
                "expiry sweep: %d checked, %d expired, %d unanswered",
                swept.checked,
                swept.expired,
                swept.unanswered,
            )
        return results
