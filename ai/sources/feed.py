"""What the boards that answer with their whole list at once share. Greenhouse and Lever
send every posting, description included, in one response, so nothing is searched or
paged: each posting is mapped by its adapter and judged here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

import pycountry

from config.config import CONFIG
from sources.base import OTHER_TITLES_KEPT, Filters, Harvest, Posting, plain_text

STORED_CHECKS_AT_ONCE = CONFIG["discovery"]["stored_checks_at_once"]


async def harvest_feed(
    rows: list[dict[str, Any]],
    to_posting: Callable[[dict[str, Any]], Posting | None],
    is_stored: Callable[[str], Awaitable[bool]],
    filters: Filters,
    limit: int | None,
) -> Harvest:
    """`to_posting` returns None for a posting outside the wanted locations."""
    harvest = Harvest(fetched=len(rows))
    by_title: list[Posting] = []
    by_skill: list[Posting] = []
    for row in rows:
        try:
            posting = to_posting(row)
        except (KeyError, TypeError, ValueError, AttributeError):
            # One malformed posting costs that posting, not the company's whole harvest.
            harvest.failed += 1
            continue
        if posting is None:
            continue
        if filters.title_wanted(posting.title):
            by_title.append(posting)
            continue
        if (
            len(harvest.otherTitles) < OTHER_TITLES_KEPT
            and posting.title not in harvest.otherTitles
        ):
            harvest.otherTitles.append(posting.title)
        if filters.skill_wanted(plain_text(posting.html)):
            by_skill.append(posting)

    checks = asyncio.Semaphore(STORED_CHECKS_AT_ONCE)

    async def known(posting: Posting) -> bool:
        async with checks:
            return await is_stored(posting.listingUrl)

    # Title matches first, so a limited run spends its budget on the surest ones.
    ordered = by_title + by_skill
    stored = await asyncio.gather(*(known(posting) for posting in ordered))
    fresh = [posting for posting, seen in zip(ordered, stored, strict=True) if not seen]
    harvest.known = len(ordered) - len(fresh)
    harvest.postings = fresh[:limit]
    harvest.bySkill = sum(not filters.title_wanted(p.title) for p in harvest.postings)
    return harvest


async def open_wanted(
    harvest: Harvest, opened: Callable[[Posting], Awaitable[Posting]], filters: Filters
) -> Harvest:
    """For a list without descriptions: `opened` fetches one posting's own and raises when
    there is none, and that posting is counted as failed."""
    found = await asyncio.gather(*map(opened, harvest.postings), return_exceptions=True)
    harvest.postings = [posting for posting in found if isinstance(posting, Posting)]
    harvest.failed += len(found) - len(harvest.postings)
    harvest.bySkill = sum(not filters.title_wanted(p.title) for p in harvest.postings)
    return harvest


def is_country(name: str) -> bool:
    return any(name in (c.name, getattr(c, "common_name", None)) for c in pycountry.countries)


def country_name(code: str) -> str | None:
    """An ISO code as the country's name, spelled as the server spells it."""
    if len(code) not in (2, 3):
        return None
    field = "alpha_2" if len(code) == 2 else "alpha_3"
    country = pycountry.countries.get(**{field: code})
    return getattr(country, "common_name", country.name) if country else None
