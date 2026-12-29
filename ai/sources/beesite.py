"""BeeSite job search (Mercedes-Benz): `POST /search`, a hundred postings at a time with
their descriptions. It has no filter that names a country in words, only its own numbers.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from sources.base import JOB_TYPES, Filters, Harvest, Posting
from sources.feed import country_name, harvest_feed
from sources.http import Fetcher

# It answers 500 to 3000.
PAGE_SIZE = 100
# shortcut: other countries read the whole board, 27 pages on 2026-12-28. Add a number,
# seen as `PositionLocation[].Country`, when another country is searched often.
COUNTRY_NUMBERS = {"India": "390"}


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    url = f"https://{source['config']['host']}/search"
    numbers = [COUNTRY_NUMBERS.get(place) for place in filters.countries or filters.locations]
    jobs = await _jobs(http, url, numbers) if all(numbers) else []
    # Nothing at all may mean the number has changed.
    jobs = jobs or await _jobs(http, url, [])

    # A job is listed once for each language of the site, in the same words. The same copy
    # has to be picked on every run for a stored job to be known.
    copies: dict[str, dict[str, Any]] = {}
    for job in sorted(jobs, key=lambda job: int(job["ID"])):
        copies.setdefault(job["PositionID"], job)
    return await harvest_feed(
        list(copies.values()),
        lambda job: _posting(job, source["name"], filters),
        is_stored,
        filters,
        limit,
    )


async def _jobs(http: Fetcher, url: str, countries: list[str | None]) -> list[dict[str, Any]]:
    first, total = await _page(http, url, countries, 1)
    starts = range(1 + PAGE_SIZE, total + 1, PAGE_SIZE)
    rest = await asyncio.gather(*(_page(http, url, countries, start) for start in starts))
    return [*first, *(job for jobs, _ in rest for job in jobs)]


async def _page(
    http: Fetcher, url: str, countries: list[str | None], start: int
) -> tuple[list[dict[str, Any]], int]:
    criteria = [{"CriterionName": "PositionLocation.Country", "CriterionValue": countries}]
    asked = {
        "LanguageCode": "EN",
        "SearchParameters": {"FirstItem": start, "CountItem": PAGE_SIZE},
        "SearchCriteria": criteria if countries else [],
    }
    result = (await http.post_json(url, asked))["SearchResult"]
    jobs = [item["MatchedObjectDescriptor"] for item in result["SearchResultItems"]]
    return jobs, result["SearchResultCountAll"]


def _posting(job: dict[str, Any], company: str, filters: Filters) -> Posting | None:
    places = [
        (place.get("CityName") or "", country_name(place.get("CountryCode") or "") or "")
        for place in job["PositionLocation"]
    ]
    location = "; ".join(dict.fromkeys(", ".join(filter(None, place)) for place in places))
    if not filters.location_wanted(location):
        return None
    countries = {country for _, country in places if country}

    parts = job["PositionFormattedDescription"][0]
    html = "\n".join(filter(None, (parts.get("Tasks"), parts.get("Qualifications"))))
    if not html:
        raise ValueError("the posting has no description")
    schedule = next((entry["Name"] for entry in job.get("PositionSchedule") or []), "")
    published = job.get("PublicationStartDate")
    return Posting(
        refId=job["PositionID"].upper(),
        title=job["PositionTitle"].strip(),
        company=company,
        location=location,
        country=countries.pop() if len(countries) == 1 else None,
        # "Full time (part time possible)" is still a full-time job.
        jobType=JOB_TYPES.get(schedule.lower().partition(" (")[0]),
        postedAt=datetime.fromisoformat(published).replace(tzinfo=UTC) if published else None,
        listingUrl=job["PositionURI"],
        html=html,
    )


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {"name": "Mercedes-Benz", "config": {"host": "jobs.api.mercedes-benz.com"}}
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None), 10)
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
