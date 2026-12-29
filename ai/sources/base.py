"""What every adapter hands back, which of those postings are wanted, and the one
path that writes them.

Tiers 1–3 read structured feeds, so no LLM runs here: the fields are the board's own.
A posting becomes a `Job` and a linked `JobDescription` whose markdown is converted
from the feed's HTML, never composed.
"""

from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime
from html import unescape
from typing import Any

from markdownify import markdownify
from pydantic import BaseModel

import config  # noqa: F401 — imported for its .env load
from agents.cleaning import strip_hidden_html
from mcp_servers.jobpilot_api import client

# Fallbacks only. A run scrapes with the account's saved Search targets
# (`/api/preference`); these apply when a field there is empty, and to a dry run.
# The page cap has no saved counterpart, so it always comes from here.
DEFAULT_TITLES = [
    part.strip()
    for part in os.environ.get(
        "SCRAPE_TITLES", "AI,GenAI,Generative,LLM,Agentic,Machine Learning,ML"
    ).split(",")
    if part.strip()
]
DEFAULT_LOCATIONS = [
    part.strip() for part in os.environ.get("SCRAPE_LOCATIONS", "India").split(",") if part.strip()
]
DEFAULT_WORKDAY_MAX_PAGES = int(os.environ.get("SCRAPE_WORKDAY_MAX_PAGES", "5"))
# Fewer for a skill: every result of a skill search needs its detail fetched before it
# can be judged, where a role search is filtered on the title for free.
DEFAULT_SKILL_MAX_PAGES = int(os.environ.get("SCRAPE_SKILL_MAX_PAGES", "2"))

SOURCE = "career_page"
# Per company: enough to show what its board calls this work.
OTHER_TITLES_KEPT = 20

# A board's own labels, lowercased, as the values the server stores.
JOB_TYPES = {"full time": "full_time", "part time": "part_time"}
WORK_MODES = {"remote": "remote", "hybrid": "hybrid", "on-site": "on_site", "onsite": "on_site"}


class Filters(BaseModel):
    """What one run keeps. Built once per run and handed to every adapter, so every
    company in a run is searched with the same targets."""

    titles: list[str]
    # Place terms a posting is matched by; a picked city is its every spelling.
    locations: list[str]
    workdayMaxPages: int
    # What a board's country facet is narrowed to. Empty means `locations`.
    countries: list[str] = []
    # Matched against the description; a posting is kept on a title OR a skill.
    skills: list[str] = []
    skillMaxPages: int = DEFAULT_SKILL_MAX_PAGES

    @classmethod
    def from_preferences(cls, saved: dict[str, Any] | None) -> Filters:
        """The saved `roles` are what titles are matched against. The page cap is not a
        saved preference — it stays with this tier's configuration."""
        saved = saved or {}
        return cls(
            titles=saved.get("roles") or DEFAULT_TITLES,
            # The server spells a picked city out; an older one sends only `locations`.
            locations=saved.get("locationTerms") or saved.get("locations") or DEFAULT_LOCATIONS,
            countries=saved.get("locationCountries") or [],
            workdayMaxPages=DEFAULT_WORKDAY_MAX_PAGES,
            skills=saved.get("skills") or [],
        )

    def title_wanted(self, title: str) -> bool:
        """Word-bounded, case-insensitive: "AI" matches "AI / ML Engineer" and "Lead AI
        Architect", not "Maintenance"."""
        return _mentions(self.titles, title)

    def skill_wanted(self, text: str) -> bool:
        """A skill named in the description, word-bounded the same way."""
        return bool(self.skills) and _mentions(self.skills, text)

    def location_wanted(self, *places: str) -> bool:
        """Word-bounded too: "India" is not "Indianapolis"."""
        return any(_mentions(self.locations, place) for place in places)

    def country_wanted(self, name: str) -> bool:
        """A country holding a wanted city is wanted, so "Bengaluru, IN" keeps India."""
        return _mentions(self.countries or self.locations, name)


def _mentions(terms: list[str], text: str) -> bool:
    """Any term as a whole word, ignoring case. Boundaries are letters and digits rather
    than `\\b`, so "C++", ".NET" and "Node.js" match where they stand alone."""
    if not terms:
        return False
    alternatives = "|".join(re.escape(term) for term in terms)
    return (
        re.search(rf"(?<![A-Za-z0-9])(?:{alternatives})(?![A-Za-z0-9])", text, re.IGNORECASE)
        is not None
    )


class Posting(BaseModel):
    refId: str
    title: str
    company: str
    location: str
    # The board's own country field. The server reads one from `location` without it.
    country: str | None = None
    jobType: str | None = None
    workMode: str | None = None
    postedAt: datetime | None = None
    listingUrl: str
    html: str


class Harvest(BaseModel):
    """One company's pull. `fetched` counts every listing seen, `known` the wanted ones
    already stored and so never fetched again, `failed` the detail fetches that
    errored — so a run report can say how much was looked at."""

    fetched: int = 0
    known: int = 0
    failed: int = 0
    # Kept because the description names a skill, not because the title has a role.
    bySkill: int = 0
    postings: list[Posting] = []
    # Titles the board returned that no wanted title matched: what the job search agent
    # reads to learn what this work is called there.
    otherTitles: list[str] = []


def dedup_hash(posting: Posting) -> str:
    """The company is part of the seed, unlike `job.compute_dedup_hash`'s
    `source|refId`: every source here is `career_page`, and two Workday tenants can
    both issue `R0001`. The cost is that a posting captured through the extension and
    scraped here is stored twice."""
    seed = f"{SOURCE}|{posting.company}|{posting.refId}".lower()
    return hashlib.sha256(seed.encode()).hexdigest()


async def ingest(posting: Posting, open_search: bool = False) -> bool:
    """Write one posting and its description. True when the job was new.

    A job that already exists but lost its description — a run that died between
    the two writes — gets it now, so a re-run repairs rather than skips."""
    created = await client.create_job(
        {
            "refId": posting.refId,
            "title": posting.title,
            "company": posting.company,
            "location": posting.location,
            "country": posting.country,
            "jobType": posting.jobType,
            "workMode": posting.workMode,
            "source": SOURCE,
            "openSearch": open_search,
            "listingUrl": posting.listingUrl,
            "postedAt": posting.postedAt.isoformat() if posting.postedAt else None,
            "dedupHash": dedup_hash(posting),
        }
    )
    job_id = created["id"]
    if created["duplicate"] and await client.get_description_for_job(job_id) is not None:
        return False

    # Hidden elements go first: converted to markdown, their text would read as part
    # of the posting, with nothing left to say it was never shown.
    markdown = markdownify(strip_hidden_html(posting.html), heading_style="ATX").strip()
    description = await client.create_description(
        {
            "url": posting.listingUrl,
            "pageTitle": posting.title,
            "markdown": markdown,
            "region": "feed",
            "textLength": len(_visible_text(posting.html)),
            "links": [posting.listingUrl],
        }
    )
    # A duplicate is linked too: a run that died before linking left it unlinked. Only
    # text another job already holds is left there — stealing it would flip it back
    # and forth on every run.
    owner = None
    if description["duplicate"]:
        owner = (await client.get_description(description["id"])).get("jobId")
    if owner in (None, job_id):
        await client.link_description(description["id"], job_id)
    return not created["duplicate"]


def plain_text(html: str) -> str:
    """The description without its markup, so a skill split by a tag still reads."""
    return unescape(re.sub(r"<[^>]+>", " ", html))


def _visible_text(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())
