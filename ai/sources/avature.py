"""Avature careers sites (Siemens, Tesco), through their own search page: six to ten rows
at a time, each with a title and a place, then a second fetch per posting.

Tesco describes a job with schema.org `JobPosting` data. Siemens does not, so there the
labelled fields of the page are read.
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from urllib.parse import parse_qsl, quote, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from sources.base import Filters, Harvest, Posting
from sources.http import Fetcher, RobotsDisallowed
from sources.jobpage import UNREADABLE, from_data, json_ld
from sources.search import Row, harvest_search, job_id

# What a row says instead of a place when the job has several.
_SEVERAL = "multiple locations"
# Siemens writes "Hybrid (Remote/Office)" and "Office/Site only".
_WORK_MODES = {"hybrid": "hybrid", "remote": "remote", "office": "on_site"}
_FIELD = ".article__content__view__field"


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    base = _base(source["config"]["host"], source["config"]["site"])

    def search(term: str, place: str, most: int) -> AsyncIterator[list[Row]]:
        return _pages(http, base, term, place, most)

    return await harvest_search(
        search,
        search,
        lambda page, url: read(page, url, source["name"]),
        http,
        is_stored,
        filters,
        limit,
    )


async def config_in(page: str, host: str, http: Fetcher) -> dict[str, str] | None:
    """The settings of the Avature site this page belongs to, from its links to the search."""
    link = re.compile(rf"https?://{re.escape(host)}/(?:[a-z]{{2}}_[A-Z]{{2}}/)?([\w-]+)/SearchJobs")
    # Tesco also has portals for agencies and managers; the public one is linked most.
    sites = Counter(link.findall(page)).most_common(1)
    if not sites:
        return None
    site = sites[0][0]
    try:
        rows, _ = await _search(http, _base(host, site), 0)
    except (httpx.HTTPError, RobotsDisallowed, *UNREADABLE):
        return None
    return {"host": host, "site": site} if rows else None


def read(page: str, url: str, company: str) -> Posting:
    data = json_ld(page)
    if data is not None:
        return from_data(data, url, company, job_id(url))

    soup = BeautifulSoup(page, "html.parser")
    title = soup.select_one('meta[property="og:title"][content]')
    if title is None:
        raise ValueError("the page has no job title")
    labelled, text, places = {}, [], []
    for field in soup.select(_FIELD):
        label, value = field.select_one(f"{_FIELD}__label"), field.select_one(f"{_FIELD}__value")
        if value is None:
            continue
        if "tf_locations" in (field.get("class") or []):
            places = [_place(item.get_text()) for item in value.select("li") or [value]]
        elif label is None:
            text.append(str(value))
        else:
            labelled[label.get_text(strip=True).lower()] = value.get_text(strip=True)
    data = {
        "title": title["content"],
        "description": "\n".join(text),
        "identifier": labelled.get("job id"),
        "datePosted": labelled.get("posted since"),
        "employmentType": labelled.get("job type"),
        "jobLocation": {"address": places},
    }
    mode = labelled.get("work mode", "").lower()
    found = next((name for word, name in _WORK_MODES.items() if mode.startswith(word)), None)
    return from_data(data, url, company, job_id(url)).model_copy(update={"workMode": found})


def _place(text: str) -> dict[str, str]:
    """ "Pune - Maharashtra - India"."""
    parts = [part.strip() for part in text.split(" - ") if part.strip()]
    return {"addressLocality": ", ".join(parts[:-1]), "addressCountry": parts[-1] if parts else ""}


def _base(host: str, site: str) -> str:
    return f"https://{host}/{site}/SearchJobs/"


async def _pages(
    http: Fetcher, base: str, term: str, place: str, most: int
) -> AsyncIterator[list[Row]]:
    # The words travel in the path, where a slash would end them.
    words = " ".join(re.sub(r'[/"\\]', " ", term).split())
    base += quote(f'"{words}" {place}', safe="")
    start: int | None = 0
    for _ in range(most):
        rows, start = await _search(http, base, start)
        if rows:
            yield rows
        if start is None:
            return


async def _search(http: Fetcher, base: str, start: int) -> tuple[list[Row], int | None]:
    """One page of rows, and where the next page starts."""
    # Each site names the offset its own way and ignores the other's name.
    page = await http.get_text(f"{base}?folderOffset={start}&jobOffset={start}" if start else base)
    soup = BeautifulSoup(page, "html.parser")
    if soup.select_one("[name=listFilterMode]") is None:
        raise ValueError("this site has no Avature search page")
    host = urlsplit(base).netloc
    rows = []
    for result in soup.select("article.article--result"):
        # "There are no jobs" is a result too, without a link.
        link = result.select_one("h3 a[href]")
        url = urljoin(base, str(link["href"])) if link else ""
        if link is None or urlsplit(url).netloc != host:
            continue
        place = result.select_one(".list-item-location")
        where = "".join(place.get_text().split("\n")).strip() if place else ""
        several = where.lower() == _SEVERAL
        rows.append(Row(url, " ".join(link.get_text().split()), "" if several else where))
    later = [
        int(value)
        for link in soup.select(".list-controls__pagination a[href]")
        for name, value in parse_qsl(urlsplit(str(link["href"])).query)
        if name.endswith("Offset") and value.isdigit() and int(value) > start
    ]
    return rows, min(later, default=None)


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {"name": "Tesco", "config": {"host": "careers.tesco.com", "site": "careers"}}
        filters = Filters.from_preferences({"roles": ["Engineer"]})
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, filters, 10)
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
