"""A careers site read through its own search: each role and skill is searched in each
wanted country, then only the postings that could match are opened."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import NamedTuple

from config.config import CONFIG
from sources.base import OTHER_TITLES_KEPT, Filters, Harvest, Posting, plain_text
from sources.http import Fetcher

STORED_CHECKS_AT_ONCE = CONFIG["discovery"]["stored_checks_at_once"]
# Workday's page cap is for a loose search; these are already narrowed by title and
# country, so they are followed further.
PAGES_PER_WORKDAY_PAGE = 4


class Row(NamedTuple):
    url: str
    title: str
    # "" when the list does not say, so the posting has to be opened to know.
    place: str = ""


async def harvest_search(
    titled: Callable[[str, str, int], AsyncIterator[list[Row]]],
    skilled: Callable[[str, str, int], AsyncIterator[list[Row]]],
    read: Callable[[str, str], Posting],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None,
) -> Harvest:
    """`titled` and `skilled` search for a term in a place, up to a number of pages, and
    `read` turns a job's page and address into a posting."""
    harvest = Harvest()
    by_title: dict[str, str] = {}
    by_skill: dict[str, str] = {}
    for place in filters.countries or filters.locations:
        for title in filters.titles:
            most = filters.workdayMaxPages * PAGES_PER_WORKDAY_PAGE
            async for rows in titled(title, place, most):
                harvest.fetched += len(rows)
                for row in _in_place(rows, filters):
                    if filters.title_wanted(row.title):
                        by_title[job_id(row.url)] = row.url
                    elif (
                        len(harvest.otherTitles) < OTHER_TITLES_KEPT
                        and row.title not in harvest.otherTitles
                    ):
                        harvest.otherTitles.append(row.title)
        for skill in filters.skills:
            async for rows in skilled(skill, place, filters.skillMaxPages):
                harvest.fetched += len(rows)
                by_skill.update((job_id(row.url), row.url) for row in _in_place(rows, filters))

    # Title matches first, so a limited run spends its budget on the surest ones.
    ordered = [*by_title.values(), *(url for job, url in by_skill.items() if job not in by_title)]
    checks = asyncio.Semaphore(STORED_CHECKS_AT_ONCE)

    async def known(url: str) -> bool:
        async with checks:
            return await is_stored(url)

    stored = await asyncio.gather(*(known(url) for url in ordered))
    fresh = [url for url, seen in zip(ordered, stored, strict=True) if not seen]
    harvest.known = len(ordered) - len(fresh)
    if limit is not None:
        fresh = fresh[:limit]

    async def opened(url: str) -> Posting:
        page = await http.get_text(url)
        # Off the loop, and one as each arrives: a skill can open hundreds of pages, and
        # parsing them in a row holds up everything else in the worker.
        return await asyncio.to_thread(read, page, url)

    found = await asyncio.gather(*(opened(url) for url in fresh), return_exceptions=True)
    for url, posting in zip(fresh, found, strict=True):
        if not isinstance(posting, Posting):
            # One unreadable posting costs that posting, not the company's whole harvest.
            harvest.failed += 1
            continue
        if not filters.location_wanted(posting.location, posting.country or ""):
            continue
        if job_id(url) not in by_title:
            if not filters.skill_wanted(plain_text(posting.html)):
                continue
            harvest.bySkill += 1
        harvest.postings.append(posting)
    return harvest


def job_id(url: str) -> str:
    return url.rstrip("/").rpartition("/")[2]


def _in_place(rows: list[Row], filters: Filters) -> list[Row]:
    return [row for row in rows if not row.place or filters.location_wanted(row.place)]
