"""The open search directory: companies beyond the user's list that hire where they look.

Common Crawl names the boards; each is asked once whether it has a job in the wanted
locations, and those that do are stored on the server, apart from the company list. No job
is read or stored here, and no model is called.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections import defaultdict
from collections.abc import Callable
from html import unescape
from typing import Any

import httpx

from mcp_servers.jobpilot_api import client
from sources import commoncrawl, greenhouse, workday
from sources.base import Filters
from sources.http import Fetcher, RobotsDisallowed

logger = logging.getLogger(__name__)

# Each Workday company is a host of its own; every Greenhouse board is on one host, where the
# Fetcher allows two requests at once.
AT_ONCE = {"workday": 16, "greenhouse": 4}
STORE_EACH = 50
OPENING = 60
_ABOUT = re.compile(r'<meta[^>]*property="og:(?:title|description)"[^>]*content="([^"]*)"')
# A site that answers in a shape nobody expected is not a company to search.
UNUSABLE = (httpx.HTTPError, RobotsDisallowed, LookupError, TypeError, ValueError, AttributeError)


async def build(
    listed: list[dict[str, Any]], filters: Filters, on_progress: Callable[[int, int, int], None]
) -> int:
    """Check every company on the platforms and store the new ones that are hiring; how many
    were added. `listed` companies are left out. `on_progress` hears (checked, total, added)."""
    skip = {_company(row) for row in listed if row.get("platform") in AT_ONCE and row.get("config")}
    names = [row["name"] for row in listed]
    companies: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for board in await commoncrawl.boards():
        if _company(board) not in skip:
            companies[_company(board)].append(board)

    slots = {platform: asyncio.Semaphore(count) for platform, count in AT_ONCE.items()}
    waiting: list[dict[str, Any]] = []
    checked = added = 0

    async def store() -> None:
        nonlocal added
        batch = waiting[:]
        waiting.clear()
        if batch:
            added += (await client.add_to_directory(batch))["added"]

    async with Fetcher() as http:

        async def one(platform: str, boards: list[dict[str, Any]]) -> None:
            nonlocal checked
            async with slots[platform]:
                found = await _hiring(platform, boards, http, filters, names)
            checked += 1
            if found is not None:
                waiting.append(found)
            if len(waiting) >= STORE_EACH:
                await store()
            if checked % STORE_EACH == 0:
                on_progress(checked, len(companies), added)

        on_progress(0, len(companies), 0)
        await asyncio.gather(*(one(platform, sites) for (platform, _), sites in companies.items()))
    await store()
    on_progress(checked, len(companies), added)
    logger.info("directory: %d companies checked, %d added", checked, added)
    return added


def _company(row: dict[str, Any]) -> tuple[str, str]:
    """A Workday tenant is one company, however many sites it has."""
    config = row["config"]
    return row["platform"], (config.get("tenant") or config.get("board") or "").casefold()


async def _hiring(
    platform: str,
    boards: list[dict[str, Any]],
    http: Fetcher,
    filters: Filters,
    listed: list[str],
) -> dict[str, Any] | None:
    """The company as the server stores it, or None when it has no job in the locations or
    is one of `listed` under another name. The server refuses the same name itself."""
    if platform == "greenhouse":
        board = boards[0]["config"]["board"]
        try:
            if not await greenhouse.hires(board, http, filters):
                return None
            name = (await greenhouse.company_name(board, http)).strip() or board
        except UNUSABLE:
            return None
        return _row(name, platform, {"board": board}, f"https://boards.greenhouse.io/{board}")

    # Its largest site: the others are mostly the same jobs again, for campus or staff.
    best: dict[str, str] | None = None
    most = 0
    for each in boards:
        try:
            jobs = await workday.jobs_near(each["config"], http, filters)
        except UNUSABLE:
            continue
        if jobs > most:
            best, most = each["config"], jobs
    if best is None:
        return None
    url = "https://{tenant}.{wd}.myworkdayjobs.com/{site}".format(**best)
    try:
        about = [unescape(text) for text in _ABOUT.findall(await http.get_text(url))]
    except UNUSABLE:
        about = []
    name = spelled(best["tenant"], about)
    if name is None:
        # "wf" says nothing, but its page says Wells Fargo, which may be listed from its
        # own site: the same jobs would be stored twice.
        if any(_named(company, text) for company in listed for text in about):
            return None
        name = best["tenant"]
    return _row(name, platform, best, url)


def _named(company: str, text: str) -> bool:
    """In the opening words, where a company names itself; further on, a page names others, such
    as LinkedIn. Case counts: Target is a company, a target is not."""
    return re.search(rf"(?<!\w){re.escape(company)}(?!\w)", text[:OPENING]) is not None


def _row(name: str, platform: str, config: dict[str, str], url: str) -> dict[str, Any]:
    # Some names carry marks that cannot be seen, which would make them another name.
    name = "".join(letter for letter in name if letter.isprintable())
    return {"name": name, "platform": platform, "config": config, "careersUrl": url}


def spelled(tenant: str, about: list[str]) -> str | None:
    """Workday gives no company name, only the tenant in the address. The company's own words
    about itself mostly spell it out: "rollsroyce" is "Rolls-Royce". None when they do not."""
    letters = r"[^A-Za-z0-9]?".join(re.escape(letter) for letter in tenant if letter.isalnum())
    pattern = re.compile(rf"(?<![A-Za-z0-9]){letters}(?![A-Za-z0-9])", re.IGNORECASE)
    for text in about:
        match = pattern.search(text)
        if match:
            return match[0]
    return None


if __name__ == "__main__":

    async def main() -> None:
        """A dry run over one company; writes nothing."""
        board = {"tenant": "rollsroyce", "wd": "wd3", "site": "professional"}
        filters = Filters.from_preferences(None)
        async with Fetcher() as http:
            print(await _hiring("workday", [{"config": board}], http, filters, []))

    asyncio.run(main())
