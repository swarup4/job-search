"""Atlassian's own careers site. Every job is in the data its list page carries, with all of
its places; the text is in the same kind of data on the job's own page.

Both pages are over 1.5 MB, so a job is opened only when its title is wanted, and a skill,
which only the text names, is not searched.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Iterator
from html import escape
from typing import Any

from sources.base import JOB_TYPES, Filters, Harvest, Posting
from sources.feed import harvest_feed, is_country, open_wanted
from sources.http import Fetcher

JOBS = "https://www.atlassian.com/company/careers/all-jobs"
JOB = "https://www.atlassian.com/company/careers/details/"

_DATA = "window._uniformPreloadedComposition="
_TAGS = {
    "paragraph": "p",
    "unordered-list": "ul",
    "ordered-list": "ol",
    "list-item": "li",
    **{f"heading-{level}": f"h{level}" for level in range(1, 7)},
}


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    jobs = [part for part in _parts(await http.get_text(JOBS)) if "applyUrl" in part]
    if not jobs:
        raise ValueError("Atlassian's careers page lists no jobs")
    harvest = await harvest_feed(
        jobs, lambda job: _posting(job, source["name"], filters), is_stored, filters, limit
    )

    async def opened(posting: Posting) -> Posting:
        html, job_type = _details(await http.get_text(posting.listingUrl))
        return posting.model_copy(update={"html": html, "jobType": job_type})

    return await open_wanted(harvest, opened, filters)


def _parts(page: str) -> Iterator[dict[str, Any]]:
    """Every object in the page's data, in the order the page shows them."""
    _, found, data = page.partition(_DATA)
    if not found:
        raise ValueError("the page carries no data")
    return _objects(json.JSONDecoder().raw_decode(data)[0])


def _objects(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from _objects(item)


def _posting(job: dict[str, Any], company: str, filters: Filters) -> Posting | None:
    # "Bengaluru - India -   Bengaluru,  560071 India", "Remote - India - Remote", or
    # "Remote - Remote", which names no place.
    places = [place.split(" - ")[:2] for place in job["locations"] or []]
    named = [(city.strip(), land.strip()) for city, land in places if land.strip() != "Remote"]
    location = "; ".join(dict.fromkeys(", ".join(place) for place in named))
    if not filters.location_wanted(location):
        return None
    lands = {land for _, land in named}
    return Posting(
        refId=job["id"],
        title=job["title"].strip(),
        company=company,
        location=location,
        country=next(iter(lands)) if len(lands) == 1 and is_country(*lands) else None,
        workMode="remote" if all(city == "Remote" for city, _ in named) else None,
        listingUrl=f"{JOB}{job['id']}",
        html="",
    )


def _details(page: str) -> tuple[str, str | None]:
    """The job's text, and its type."""
    html, job_type = [], None
    begun = False
    for part in _parts(page):
        given = part.get("parameters")
        # Anything above the job's own heading is a notice about the site.
        if part.get("type") == "jobPostingSubheading":
            begun = True
            name = (given.get("type") or {}).get("value") or ""
            job_type = JOB_TYPES.get(name.lower().replace("-", " "))
        elif begun and part.get("type") == "bodyContent":
            html.append(_html(given["body"]["value"]))
    text = "\n".join(filter(None, html))
    if not text:
        raise ValueError("the posting has no description")
    return text, job_type


def _html(node: dict[str, Any]) -> str:
    if node["nodeType"] == "text":
        text = escape(node["value"])
        return f"<b>{text}</b>" if text.strip() and node.get("marks") else text
    inside = "".join(_html(child) for child in node.get("content") or [])
    tag = _TAGS.get(node["nodeType"])
    return f"<{tag}>{inside}</{tag}>" if tag and inside.strip() else inside


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        async with Fetcher() as http:
            source = {"name": "Atlassian", "config": {}}
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None), 10)
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
