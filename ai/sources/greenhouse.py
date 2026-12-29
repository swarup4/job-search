"""Greenhouse: `GET /v1/boards/{board}/jobs?content=true`, every posting with its
description in one response.

`location` is free text and often names no country ("Bengaluru", "Bangalore, IND",
"Remote"). The posting's offices do, so the country is read from them.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime
from html import unescape
from typing import Any

from sources.base import Filters, Harvest, Posting
from sources.feed import country_name, harvest_feed
from sources.http import Fetcher

API = "https://boards-api.greenhouse.io/v1/boards"


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    data = await http.get_json(f"{API}/{source['config']['board']}/jobs?content=true")
    return await harvest_feed(
        data["jobs"],
        lambda job: _posting(job, source["name"], filters),
        is_stored,
        filters,
        limit,
    )


async def hires(board: str, http: Fetcher, filters: Filters) -> bool:
    """Whether any job's location names a wanted place. The list without descriptions is a
    tenth of the size, but leaves out the offices, so a board whose every location is a bare
    city of a wanted country is missed."""
    jobs = (await http.get_json(f"{API}/{board}/jobs"))["jobs"]
    return any(filters.location_wanted(_spelled(job["location"]["name"])) for job in jobs)


async def company_name(board: str, http: Fetcher) -> str:
    return (await http.get_json(f"{API}/{board}"))["name"]


def _posting(job: dict[str, Any], company: str, filters: Filters) -> Posting | None:
    location = "; ".join(_spelled(p) for p in job["location"]["name"].split(";") if p.strip())
    country = _office_country(job.get("offices") or [], filters)
    if not filters.location_wanted(location, country or ""):
        return None
    if country and country not in location:
        location = f"{location}, {country}" if location else country

    published = job.get("first_published")
    return Posting(
        # The posting's id, not `requisition_id`: one requisition can have several postings.
        refId=str(job["id"]),
        title=job["title"].strip(),
        company=company,
        location=location,
        country=country,
        postedAt=datetime.fromisoformat(published) if published else None,
        listingUrl=job["absolute_url"],
        # The description arrives as escaped HTML.
        html=unescape(job.get("content") or ""),
    )


def _spelled(place: str) -> str:
    """ "Bangalore, IND" as "Bangalore, India". Two letters are left alone: "CA" is
    California far more often than Canada."""
    head, comma, tail = place.strip().rpartition(",")
    name = country_name(tail.strip()) if len(tail.strip()) == 3 else None
    return f"{head}{comma} {name}".strip() if name else place.strip()


def _office_country(offices: list[dict[str, Any]], filters: Filters) -> str | None:
    """The wanted country every office of the posting is in. Offices in several countries
    say nothing about which one the job is in, so they give None."""
    tails = {
        _spelled(office.get("location") or office["name"]).rpartition(",")[2].strip()
        for office in offices
    }
    if len(tails) != 1:
        return None
    tail = tails.pop()
    return tail if tail in (filters.countries or filters.locations) else None


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {"name": "Zscaler", "config": {"board": "zscaler"}}
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None))
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings[:15]:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
