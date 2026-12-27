"""Careers sites that list every job in their sitemap and describe each one with
schema.org `JobPosting` data, which both exist for search engines to read.

A sitemap gives an address and nothing else, so a title is first judged on the words in
that address. The place is known only once the page is fetched. A skill is named only in
the description, and reading every page for one is too much to ask of a site, so skills
are not searched here.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

import httpx

from config.config import CONFIG
from sources.base import JOB_TYPES, OTHER_TITLES_KEPT, Filters, Harvest, Posting, plain_text
from sources.feed import country_name
from sources.http import Fetcher, RobotsDisallowed

logger = logging.getLogger(__name__)

STORED_CHECKS_AT_ONCE = CONFIG["discovery"]["stored_checks_at_once"]
# Between batches a limited run can stop. Requests are capped per host by the Fetcher.
BATCH = 10
# shortcut: only the newest matches are read, and one outside the wanted places is read
# again on every run. Remember refused addresses if a board regularly reaches this.
MOST_PAGES = 300

_JOB = re.compile(r"/jobs?/(?P<rest>[^?#]*\d[^?#]*)$")
_DATA = re.compile(
    r"<script[^>]*application/ld(?:\+|&#x2B;|&#43;)json[^>]*>(.*?)</script>",
    re.DOTALL | re.IGNORECASE,
)


async def fetch(
    source: dict[str, Any],
    http: Fetcher,
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None = None,
) -> Harvest:
    jobs = await _jobs(source["config"]["host"], http)
    if not jobs:
        raise ValueError("the sitemap lists no jobs")

    harvest = Harvest(fetched=len(jobs))
    as_words = filters.model_copy(update={"titles": _spellings(filters.titles)})
    wanted: list[str] = []
    for url, words in jobs:
        if as_words.title_wanted(words):
            wanted.append(url)
        elif len(harvest.otherTitles) < OTHER_TITLES_KEPT and words not in harvest.otherTitles:
            harvest.otherTitles.append(words)

    checks = asyncio.Semaphore(STORED_CHECKS_AT_ONCE)

    async def known(url: str) -> bool:
        async with checks:
            return await is_stored(url)

    stored = await asyncio.gather(*(known(url) for url in wanted))
    fresh = [url for url, seen in zip(wanted, stored, strict=True) if not seen]
    harvest.known = len(wanted) - len(fresh)
    if len(fresh) > MOST_PAGES:
        logger.warning(
            "%s: reading the newest %d of %d matches", source["name"], MOST_PAGES, len(fresh)
        )

    for start in range(0, min(len(fresh), MOST_PAGES), BATCH):
        if limit is not None and len(harvest.postings) >= limit:
            break
        urls = fresh[start : min(start + BATCH, MOST_PAGES)]
        pages = await asyncio.gather(*(http.get_text(url) for url in urls), return_exceptions=True)
        for url, page in zip(urls, pages, strict=True):
            if isinstance(page, BaseException):
                harvest.failed += 1
                continue
            try:
                posting = _posting(page, url, source["name"])
            except (LookupError, TypeError, ValueError, AttributeError):
                # One malformed posting costs that posting, not the company's whole harvest.
                harvest.failed += 1
                continue
            places = [posting.location, posting.country or ""]
            if filters.title_wanted(posting.title) and filters.location_wanted(*places):
                harvest.postings.append(posting)
    harvest.postings = harvest.postings[:limit]
    return harvest


async def readable(host: str, http: Fetcher) -> bool:
    """Whether `fetch` could read this site: it lists jobs, and the newest describes itself."""
    try:
        jobs = await _jobs(host, http)
        if not jobs:
            return False
        _posting(await http.get_text(jobs[0][0]), jobs[0][0], "")
    except (httpx.HTTPError, RobotsDisallowed, LookupError, TypeError, ValueError, AttributeError):
        return False
    return True


async def _jobs(host: str, http: Fetcher) -> list[tuple[str, str]]:
    """Every job's address and the words in it, newest first."""
    entries = await _entries(f"https://{host}/sitemap.xml", http)
    nested = [url for url, _ in entries if urlsplit(url).path.endswith(".xml")]
    for part in await asyncio.gather(*(_entries(url, http) for url in nested if _on(host, url))):
        entries += part

    # Sorted by address, then by date: a site in several languages lists a job once in
    # each, and the same one has to be picked on every run for a stored job to be known.
    entries.sort()
    entries.sort(key=lambda entry: entry[1], reverse=True)
    dated: dict[str, str] = {}
    addresses: dict[str, str] = {}
    for url, changed in entries:
        key = _key(url)
        if key is None or not _on(host, url):
            continue
        dated.setdefault(key, changed)
        addresses[key] = min(url, addresses.get(key, url))
    return [(addresses[key], _words(addresses[key])) for key in dated]


async def _entries(url: str, http: Fetcher) -> list[tuple[str, str]]:
    try:
        root = ElementTree.fromstring(await http.get_xml(url))
    except ElementTree.ParseError as error:
        raise ValueError(f"{url} is not a sitemap") from error
    found = []
    for entry in root:
        # Tags carry the sitemap namespace, which not every site spells the same.
        fields = {child.tag.rpartition("}")[2]: (child.text or "").strip() for child in entry}
        if fields.get("loc"):
            found.append((fields["loc"], fields.get("lastmod", "")))
    return found


def _on(host: str, url: str) -> bool:
    """A sitemap is the site's own text: it may not send this tier to another host."""
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc.lower() == host.lower()


def _key(url: str) -> str | None:
    """The part of a job's address that is its own: `/jobs/<id>/<title>/`, the title and
    id in one, or `/job/<city>/<title>/<company>/<id>`. None when it is not a job."""
    match = _JOB.search(url)
    if match is None:
        return None
    parts = match["rest"].strip("/").split("/")
    return parts[-1] if parts[-1].isdigit() else parts[0]


def _words(url: str) -> str:
    parts = unquote(urlsplit(url).path).strip("/").lower().split("/")
    slug = next(part for part in reversed(parts) if not part.isdigit())
    # "AI/ML" loses its slash in an address.
    return re.sub(r"\baiml\b", "ai ml", re.sub(r"[\W_]+", " ", slug)).strip()


def _spellings(titles: list[str]) -> list[str]:
    """Titles as an address may spell them: "Front-End" as "front end" or "frontend"."""
    found = set()
    for title in titles:
        found.add(re.sub(r"[\W_]+", " ", title.lower()).strip())
        found.add(re.sub(r"[^\w ]|_", "", title.lower()).strip())
    return sorted(found - {""})


def _posting(page: str, url: str, company: str) -> Posting:
    data = _job_data(page)
    html = data["description"]
    if not plain_text(html).strip():
        raise ValueError("the posting has no description")
    places, countries = _places(data.get("jobLocation"))
    country = countries.pop() if len(countries) == 1 else None
    location = "; ".join(places)
    if country and country not in location:
        location = f"{location}, {country}" if location else country

    reference = data.get("identifier")
    if isinstance(reference, dict):
        reference = reference.get("value")
    kind = data.get("employmentType")
    posted = data.get("datePosted")
    date = datetime.fromisoformat(posted) if posted else None
    return Posting(
        refId=str(reference or _key(url)),
        title=data["title"].strip(),
        company=company,
        location=location,
        country=country,
        jobType=JOB_TYPES.get(kind.lower().replace("_", " ")) if isinstance(kind, str) else None,
        workMode="remote" if data.get("jobLocationType") == "TELECOMMUTE" else None,
        postedAt=date.replace(tzinfo=UTC) if date and date.tzinfo is None else date,
        listingUrl=url,
        html=html,
    )


def _job_data(page: str) -> dict[str, Any]:
    for block in _DATA.findall(page):
        try:
            # Not strict: some descriptions carry raw line breaks.
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for item in _many(data):
            for entry in _many(item.get("@graph", item) if isinstance(item, dict) else item):
                if isinstance(entry, dict) and entry.get("@type") == "JobPosting":
                    return entry
    raise ValueError("the page has no JobPosting data")


def _places(found: Any) -> tuple[list[str], set[str]]:
    places: list[str] = []
    countries: set[str] = set()
    for place in _many(found):
        for address in _many(place.get("address")):
            country = address.get("addressCountry") or ""
            if isinstance(country, dict):
                country = country.get("name") or ""
            country = country_name(country) or country
            if country:
                countries.add(country)
            parts = [address.get("addressLocality"), address.get("addressRegion")]
            name = ", ".join(dict.fromkeys(part.strip() for part in parts if part))
            if name and name not in places:
                places.append(name)
    return places, countries


def _many(value: Any) -> list[Any]:
    """schema.org allows one of a thing, or a list of them."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


if __name__ == "__main__":

    async def nothing_stored(url: str) -> bool:
        return False

    async def main() -> None:
        """A dry run: pulls and filters for real, writes nothing."""
        source = {"name": "Fidelity", "config": {"host": "jobs.fidelity.com"}}
        filters = Filters.from_preferences({"roles": ["Engineer", "Analyst"]})
        async with Fetcher() as http:
            harvest = await fetch(source, http, nothing_stored, filters, 10)
        print(f"{harvest.fetched} listings seen, {len(harvest.postings)} wanted")
        for posting in harvest.postings:
            print(f"  {posting.refId:<14} {posting.title}  —  {posting.location}")

    asyncio.run(main())
