"""Oracle Recruiting Cloud: `GET /hcmRestApi/resources/latest/recruitingCEJobRequisitions`,
200 at a time, then a second call per posting for its description.

A list row already names the title, the places and the country, so one pass over the
wanted country is judged here for free. Only a skill needs its own search, because it is
named in the description alone.

A site number Oracle does not know is answered with the host's default site, not an
error. Read a new one off the careers page before adding it.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime
from typing import Any
from urllib.parse import quote

from config.config import CONFIG
from sources.base import (
    JOB_TYPES,
    OTHER_TITLES_KEPT,
    WORK_MODES,
    Filters,
    Harvest,
    Posting,
    plain_text,
)
from sources.feed import country_name
from sources.http import Fetcher, RobotsDisallowed

# The most Oracle returns, whatever is asked for.
PAGE_SIZE = 200
STORED_CHECKS_AT_ONCE = CONFIG["discovery"]["stored_checks_at_once"]
# The company's own "about us" sections are left out: they are the same on every posting.
DESCRIPTION_FIELDS = (
    "ExternalDescriptionStr",
    "ExternalResponsibilitiesStr",
    "ExternalQualificationsStr",
)


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    host, site = source["config"]["host"], source["config"]["site"]
    api = f"https://{host}/hcmRestApi/resources/latest"
    pages = f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}"

    # As on Workday: a disallowed careers page is the company saying no, even where
    # robots.txt does not name the API path.
    if not await http.allowed(f"{pages}/"):
        raise RobotsDisallowed(f"{pages}/")

    first = await _search(http, api, site, "facetsList=LOCATIONS,limit=1")
    place = _country_facet(first.get("locationsFacet") or [], filters)

    harvest = Harvest()
    by_title: dict[str, dict[str, Any]] = {}
    async for rows in _pages(http, api, site, place):
        harvest.fetched += len(rows)
        for row in rows:
            title = row.get("Title") or ""
            if not filters.location_wanted(*_places(row)):
                continue
            if filters.title_wanted(title):
                by_title[row["Id"]] = row
            elif (
                title
                and len(harvest.otherTitles) < OTHER_TITLES_KEPT
                and title not in harvest.otherTitles
            ):
                harvest.otherTitles.append(title)

    by_skill: dict[str, dict[str, Any]] = {}
    for skill in filters.skills:
        # Encoded because a comma or semicolon would end the search term early.
        keyword = "keyword=" + quote('"' + skill.replace('"', "") + '"', safe="")
        async for rows in _pages(http, api, site, [*place, keyword], filters.skillMaxPages):
            harvest.fetched += len(rows)
            by_skill.update(
                (row["Id"], row)
                for row in rows
                if row["Id"] not in by_title and filters.location_wanted(*_places(row))
            )

    # Title matches first, so a limited run spends its budget on the surest ones.
    ordered = [*by_title.values(), *by_skill.values()]
    checks = asyncio.Semaphore(STORED_CHECKS_AT_ONCE)

    async def known(row: dict[str, Any]) -> bool:
        async with checks:
            return await is_stored(f"{pages}/job/{row['Id']}")

    stored = await asyncio.gather(*(known(row) for row in ordered))
    fresh = [row for row, seen in zip(ordered, stored, strict=True) if not seen]
    harvest.known = len(ordered) - len(fresh)
    if limit is not None:
        fresh = fresh[:limit]

    details = await asyncio.gather(
        *(http.get_json(_detail_url(api, site, row["Id"])) for row in fresh),
        return_exceptions=True,
    )
    for row, detail in zip(fresh, details, strict=True):
        if isinstance(detail, BaseException):
            harvest.failed += 1
            continue
        try:
            posting = _posting(row, detail["items"][0], source["name"], pages)
        except (LookupError, TypeError, ValueError):
            # One malformed posting costs that posting, not the company's whole harvest.
            harvest.failed += 1
            continue
        if row["Id"] in by_skill:
            if not filters.skill_wanted(plain_text(posting.html)):
                continue
            harvest.bySkill += 1
        harvest.postings.append(posting)
    return harvest


async def _pages(
    http: Fetcher, api: str, site: str, terms: list[str], most: int | None = None
) -> AsyncIterator[list[dict[str, Any]]]:
    """Every page of one search, or the first `most`."""
    page = 0
    while most is None or page < most:
        found = await _search(
            http, api, site, ",".join([f"limit={PAGE_SIZE}", f"offset={page * PAGE_SIZE}", *terms])
        )
        rows = found["requisitionList"]
        if rows:
            yield rows
        page += 1
        if not rows or page * PAGE_SIZE >= found["TotalJobsCount"]:
            return


async def _search(http: Fetcher, api: str, site: str, terms: str) -> dict[str, Any]:
    data = await http.get_json(
        f"{api}/recruitingCEJobRequisitions?onlyData=true"
        f"&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={site},{terms}"
    )
    return data["items"][0]


def _detail_url(api: str, site: str, job_id: str) -> str:
    return (
        f"{api}/recruitingCEJobRequisitionDetails?onlyData=true&expand=all"
        f'&finder=ById;Id="{job_id}",siteNumber={site}'
    )


def _country_facet(facet: list[dict[str, Any]], filters: Filters) -> list[str]:
    """The search term that narrows a list to the wanted countries. The facet names only
    the ten busiest places, so unless it has every wanted one the whole board is read:
    narrowing to some would silently lose the rest."""
    ids = {value["Name"]: str(value["Id"]) for value in facet}
    wanted = filters.countries or filters.locations
    if not all(name in ids for name in wanted):
        return []
    return ["selectedLocationsFacet=" + ";".join(ids[name] for name in wanted)]


def _places(row: dict[str, Any]) -> list[str]:
    places = [row.get("PrimaryLocation") or ""]
    places += [other.get("Name") or "" for other in row.get("secondaryLocations") or []]
    return [place for place in places if place]


def _posting(row: dict[str, Any], detail: dict[str, Any], company: str, pages: str) -> Posting:
    html = "\n".join(detail[field] for field in DESCRIPTION_FIELDS if detail.get(field))
    # Some Honeywell postings fill in only the summary.
    html = html or detail.get("ShortDescriptionStr") or ""
    if not plain_text(html).strip():
        raise ValueError("the posting has no description")
    posted = detail.get("ExternalPostedStartDate")
    return Posting(
        refId=row["Id"],
        title=row["Title"].strip(),
        company=company,
        location="; ".join(_places(row)),
        country=country_name(row.get("PrimaryLocationCountry") or ""),
        jobType=JOB_TYPES.get((detail.get("JobSchedule") or "").lower()),
        # The label, not the code: Dell shows the code ORA_REMOTE as "Field".
        workMode=WORK_MODES.get((detail.get("WorkplaceType") or "").lower()),
        postedAt=datetime.fromisoformat(posted) if posted else None,
        listingUrl=f"{pages}/job/{row['Id']}",
        html=html,
    )


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {
            "name": "Honeywell",
            "config": {"host": "ibqbjb.fa.ocs.oraclecloud.com", "site": "CX_1"},
        }
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, Filters.from_preferences(None))
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings[:15]:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
