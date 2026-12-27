"""Lever: `GET /v0/postings/{board}?mode=json`, every posting with its description in
one response. Its robots.txt asks for a second between requests, and one company is one
request, so companies take turns here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from html import escape
from typing import Any

from sources.base import Filters, Harvest, Posting
from sources.feed import country_name, harvest_feed
from sources.http import Fetcher

API = "https://api.lever.co/v0/postings"
CRAWL_DELAY = 1.0
WORK_MODES = {"remote": "remote", "hybrid": "hybrid", "onsite": "on_site", "on-site": "on_site"}

_turn = asyncio.Lock()


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    async with _turn:
        rows = await http.get_json(f"{API}/{source['config']['board']}?mode=json")
        await asyncio.sleep(CRAWL_DELAY)
    return await harvest_feed(
        rows, lambda job: _posting(job, source["name"], filters), is_stored, filters, limit
    )


def _posting(job: dict[str, Any], company: str, filters: Filters) -> Posting | None:
    categories = job["categories"]
    country = country_name(job.get("country") or "")
    places = categories.get("allLocations") or [categories.get("location") or ""]
    if not filters.location_wanted(country or "", *places):
        return None
    location = "; ".join(place for place in places if place)
    if country and country not in location:
        location = f"{location}, {country}" if location else country

    created = job.get("createdAt")
    return Posting(
        refId=job["id"],
        title=job["text"].strip(),
        company=company,
        location=location,
        country=country,
        jobType=_job_type(categories.get("commitment") or ""),
        workMode=WORK_MODES.get((job.get("workplaceType") or "").lower()),
        postedAt=datetime.fromtimestamp(created / 1000, UTC) if created else None,
        listingUrl=job["hostedUrl"],
        html=_html(job),
    )


def _job_type(commitment: str) -> str | None:
    """Companies word this themselves: "Full-Time", "Full time", "Full-time Employment"."""
    words = commitment.lower().replace("-", " ")
    if words.startswith("full time"):
        return "full_time"
    return "part_time" if words.startswith("part time") else None


def _html(job: dict[str, Any]) -> str:
    """The posting as its page shows it. The requirements are in `lists`, not in
    `description`."""
    lists = "".join(
        f"<h3>{escape(part['text'])}</h3><ul>{part['content']}</ul>"
        for part in job.get("lists") or []
    )
    return f"{job.get('description') or ''}{lists}{job.get('additional') or ''}"


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {"name": "Mindtickle", "config": {"board": "mindtickle"}}
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None))
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings[:15]:
            print(f"  {posting.title}  —  {posting.location}")

    asyncio.run(main())
