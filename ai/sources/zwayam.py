"""Zwayam careers sites (Persistent, Cyient, Coforge). One public search answers for all of
them, ten or so postings at a time, so a board is read whole. It cuts each description off
at 300 characters, so a posting that is wanted has its full text fetched after.

The search belongs to Zwayam, not to the company, so the company's own site is asked first
whether its jobs may be read.
"""

from __future__ import annotations

import asyncio
import json
import re
from base64 import b64decode, b64encode
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

from sources.base import Filters, Harvest, Posting
from sources.feed import harvest_feed, is_country
from sources.http import Fetcher

API = "https://public.zwayam.com/jobs/search"
DETAIL = "https://public.zwayam.com/jobs-service/v1/jobs/careersite"
# shortcut: only the newest are read. The biggest board had 581 on 2026-12-28; search by
# title instead if one passes this.
MOST_JOBS = 2000
# Seconds between full texts. Zwayam answers 403 to most of them when they come two at a
# time without a break; at this pace none of 136 was refused on 2026-12-28.
PAUSE = 1.0

_BASE = re.compile(r'<base\s+href="([^"]+)"')
_SCRIPT = re.compile(r'src="(main[.-][\w.-]+\.js)"')
_COMPANY = re.compile(r'COMPANYID:\s*"([\w+/=]+)"')


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    host, company = source["config"]["host"], source["config"]["company"]
    home = _home(host, await http.get_text(f"https://{host}/"))

    first, total = await _search(http, host, company, 0)
    starts = range(len(first), min(total, MOST_JOBS), len(first)) if first else range(0)
    rest = await asyncio.gather(*(_search(http, host, company, start) for start in starts))
    # A job edited during the read moves to the front, and can be answered twice.
    jobs = {job["id"]: job for rows in (first, *(rows for rows, _ in rest)) for job in rows}
    harvest = await harvest_feed(
        list(jobs.values()),
        lambda job: _posting(job, source["name"], home, filters),
        is_stored,
        filters,
        limit,
    )

    wanted = harvest.postings
    texts = await asyncio.gather(
        *(_description(http, company, posting) for posting in wanted), return_exceptions=True
    )
    harvest.postings = []
    for posting, text in zip(wanted, texts, strict=True):
        # The preview is never stored in place of a description that could not be read.
        if isinstance(text, str) and text:
            harvest.postings.append(posting.model_copy(update={"html": text}))
        else:
            harvest.failed += 1
    harvest.bySkill = sum(not filters.title_wanted(p.title) for p in harvest.postings)
    return harvest


async def _description(http: Fetcher, company: str, posting: Posting) -> str:
    asked = {
        "jobUrl": posting.listingUrl.rpartition("/")[2],
        "externalSource": "CAREERSITE",
        "campusUrl": "empty",
        "companyId": company,
    }
    job = await http.post_json_slowly(DETAIL, asked, PAUSE)
    # Coforge and ITC Infotech put half of the posting in `role`.
    return "\n".join(part for part in (job.get("longDescription"), job.get("role")) if part)


async def config_in(page: str, host: str, http: Fetcher) -> dict[str, str] | None:
    """The settings of the Zwayam site this page belongs to. The company's number is only
    in the site's script."""
    script = _SCRIPT.search(page)
    if script is None:
        return None
    found = _COMPANY.search(await http.get_text(urljoin(_home(host, page), script[1])))
    if found is None:
        return None
    company = b64decode(found[1]).decode()
    return {"host": host, "company": company} if company.isdigit() else None


def _home(host: str, page: str) -> str:
    """Where the site's own pages sit: Cyient's are under `/cyient/`."""
    base = _BASE.search(page)
    return urljoin(f"https://{host}/", base[1] if base else "/")


async def _search(
    http: Fetcher, host: str, company: str, start: int
) -> tuple[list[dict[str, Any]], int]:
    wanted = {
        "paginationStartNo": start,
        "selectedCall": "sort",
        "sortCriteria": {"name": "modifiedDate", "isAscending": False},
        "anyOfTheseWords": "",
    }
    answer = await http.post_form(
        API,
        {
            "filterCri": json.dumps(wanted),
            "domain": host,
            "companyId": b64encode(company.encode()).decode(),
        },
    )
    # A company it does not know gets a 200 with no data.
    if not answer.get("data"):
        raise ValueError("Zwayam has no board for this host and company")
    data = answer["data"]
    return [row["_source"] for row in data["data"]], data["totalCount"]


def _posting(job: dict[str, Any], company: str, home: str, filters: Filters) -> Posting | None:
    # The free text may name only a city ("PUNE"); the records, when there are any, are full.
    places = job.get("jobLocationRecord") or []
    full = [place["formattedLocation"] for place in places if place.get("formattedLocation")]
    location = "; ".join(dict.fromkeys(full)) or (job.get("location") or "").strip()
    countries = {place["country"] for place in places if place.get("country")}
    if not countries and is_country(last := location.rpartition(",")[2].strip()):
        countries = {last}
    country = countries.pop() if len(countries) == 1 else None
    if not filters.location_wanted(location, country or ""):
        return None
    created = job.get("createdDate")
    return Posting(
        refId=str(job.get("jobCode") or job["id"]),
        title=job["jobTitle"].strip(),
        company=company,
        location=location,
        country=country,
        postedAt=datetime.fromtimestamp(created / 1000, UTC) if created else None,
        listingUrl=urljoin(home, f"jobview/{job['jobUrl']}"),
        # Only judged for skills, then replaced by the full text.
        html=" ".join([job.get("mediumDescription") or "", *(job.get("parsed_skills") or [])]),
    )


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        config = {"host": "careers.cyient.com", "company": "15486"}
        source = {"name": "Cyient", "config": config}
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None), 10)
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
