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

from sources.base import Filters, Harvest
from sources.http import Fetcher, RobotsDisallowed
from sources.jobpage import UNREADABLE, read
from sources.search import Row, harvest_search, job_id

PAGE_SIZE = 25


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    host = source["config"]["host"]

    def titled(title: str, place: str, most: int) -> AsyncIterator[list[Row]]:
        return _pages(http, host, {"title": title, "locationsearch": place}, most)

    def skilled(skill: str, place: str, most: int) -> AsyncIterator[list[Row]]:
        terms = {"q": '"' + skill.replace('"', "") + '"', "locationsearch": place}
        return _pages(http, host, terms, most)

    return await harvest_search(
        titled,
        skilled,
        lambda page, url: read(page, url, source["name"], job_id(url)),
        http,
        is_stored,
        filters,
        limit,
    )


async def readable(host: str, http: Fetcher) -> bool:
    try:
        return bool(await _search(http, host, {}, 0))
    except (httpx.HTTPError, RobotsDisallowed, *UNREADABLE):
        return False


async def _pages(
    http: Fetcher, host: str, terms: dict[str, str], most: int
) -> AsyncIterator[list[Row]]:
    for page in range(most):
        rows = await _search(http, host, terms, page * PAGE_SIZE)
        if rows:
            yield rows
        if len(rows) < PAGE_SIZE:
            return


async def _search(http: Fetcher, host: str, terms: dict[str, str], start: int) -> list[Row]:
    """Each row's address and title."""
    order = {"sortColumn": "referencedate", "sortDirection": "desc", "startrow": str(start)}
    base = f"https://{host}/search/"
    page = await http.get_text(f"{base}?{urlencode({'q': '', **terms, **order})}")
    soup = BeautifulSoup(page, "html.parser")
    if soup.select_one("#searchresults, .searchResultsShell, #noresults") is None:
        raise ValueError("this site has no SuccessFactors search page")
    links = [row.select_one("a.jobTitle-link") for row in soup.select("tr.data-row")]
    return [
        Row(urljoin(base, str(link["href"])), " ".join(link.get_text().split()))
        for link in links
        if link is not None
    ]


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
