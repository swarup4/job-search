"""SAP SuccessFactors careers sites, through their own search page: 25 rows at a time,
each with a title and a place, then a second fetch per posting for its description.

Only sites whose search page is built by the server answer here. The newer design
(Wipro, HCLTech, Standard Chartered) fills its list from an address robots.txt forbids,
so those are read through `sitemap`.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from urllib.parse import urlencode, urljoin

import httpx
from bs4 import BeautifulSoup

from config.config import CONFIG
from sources.base import OTHER_TITLES_KEPT, Filters, Harvest, plain_text
from sources.http import Fetcher, RobotsDisallowed
from sources.jobpage import UNREADABLE, read

PAGE_SIZE = 25
STORED_CHECKS_AT_ONCE = CONFIG["discovery"]["stored_checks_at_once"]
# Workday's page cap is for a loose search; this one is already narrowed by title and
# country, so it is followed further.
PAGES_PER_WORKDAY_PAGE = 4


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    host = source["config"]["host"]
    harvest = Harvest()
    by_title: dict[str, str] = {}
    by_skill: dict[str, str] = {}
    for place in filters.countries or filters.locations:
        for title in filters.titles:
            most = filters.workdayMaxPages * PAGES_PER_WORKDAY_PAGE
            async for rows in _pages(http, host, {"title": title, "locationsearch": place}, most):
                harvest.fetched += len(rows)
                for url, found in rows:
                    if filters.title_wanted(found):
                        by_title[_id(url)] = url
                    elif (
                        len(harvest.otherTitles) < OTHER_TITLES_KEPT
                        and found not in harvest.otherTitles
                    ):
                        harvest.otherTitles.append(found)
        for skill in filters.skills:
            terms = {"q": '"' + skill.replace('"', "") + '"', "locationsearch": place}
            async for rows in _pages(http, host, terms, filters.skillMaxPages):
                harvest.fetched += len(rows)
                by_skill.update((_id(url), url) for url, _ in rows)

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

    pages = await asyncio.gather(*(http.get_text(url) for url in fresh), return_exceptions=True)
    for url, page in zip(fresh, pages, strict=True):
        if isinstance(page, BaseException):
            harvest.failed += 1
            continue
        try:
            posting = read(page, url, source["name"], _id(url))
        except UNREADABLE:
            # One malformed posting costs that posting, not the company's whole harvest.
            harvest.failed += 1
            continue
        if not filters.location_wanted(posting.location, posting.country or ""):
            continue
        if _id(url) not in by_title:
            if not filters.skill_wanted(plain_text(posting.html)):
                continue
            harvest.bySkill += 1
        harvest.postings.append(posting)
    return harvest


async def readable(host: str, http: Fetcher) -> bool:
    try:
        return bool(await _search(http, host, {}, 0))
    except (httpx.HTTPError, RobotsDisallowed, *UNREADABLE):
        return False


async def _pages(
    http: Fetcher, host: str, terms: dict[str, str], most: int
) -> AsyncIterator[list[tuple[str, str]]]:
    for page in range(most):
        rows = await _search(http, host, terms, page * PAGE_SIZE)
        if rows:
            yield rows
        if len(rows) < PAGE_SIZE:
            return


async def _search(
    http: Fetcher, host: str, terms: dict[str, str], start: int
) -> list[tuple[str, str]]:
    """Each row's address and title."""
    order = {"sortColumn": "referencedate", "sortDirection": "desc", "startrow": str(start)}
    base = f"https://{host}/search/"
    page = await http.get_text(f"{base}?{urlencode({'q': '', **terms, **order})}")
    soup = BeautifulSoup(page, "html.parser")
    if soup.select_one("#searchresults, .searchResultsShell, #noresults") is None:
        raise ValueError("this site has no SuccessFactors search page")
    links = [row.select_one("a.jobTitle-link") for row in soup.select("tr.data-row")]
    return [
        (urljoin(base, str(link["href"])), " ".join(link.get_text().split()))
        for link in links
        if link is not None
    ]


def _id(url: str) -> str:
    return url.rstrip("/").rpartition("/")[2]


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {"name": "Birlasoft", "config": {"host": "jobs.birlasoft.com"}}
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None), 10)
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
