"""The job search agent: searches, reads what came back, and decides what to search next.

The first search is the user's own Search targets, unchanged. While the run is short of
its goal, the model sees what each search found and the titles the companies did return,
and picks the next search or stops. It chooses titles and skills only: the companies and
locations stay the user's, and it stores jobs through the same path as any run.

| guard      | rule                                                                  |
|------------|-----------------------------------------------------------------------|
| searches   | at most `MAX_SEARCHES`, each different from the ones before            |
| titles     | a bare "Engineer" or "Manager" is refused: it would match everything  |
| skills     | only a skill the user's profile or Search targets already name        |
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from agents.evidence import flatten, slug
from config.llm import UNTRUSTED_RULE, GenerationError, as_document, generate
from mcp_servers.jobpilot_api import client
from sources import run as scrape
from sources.base import Filters

logger = logging.getLogger(__name__)

SEARCH_VERSION = 1
MAX_SEARCHES = 4
SEARCH_REPLY = 512
OTHER_TITLES_SHOWN = 40
PROFILE_CHARS = 2_500

# On its own, each of these matches most of a company's board.
GENERIC_TITLES = {
    "analyst", "architect", "associate", "consultant", "developer", "engineer", "lead",
    "manager", "principal", "senior", "software", "specialist", "staff", "technology",
}  # fmt: skip

SEARCH_SYSTEM = f"""You search company career sites for jobs that fit one candidate.

{UNTRUSTED_RULE}

You are given `candidate`, `searches` (what was tried and what it found) and `other_titles` (titles the companies returned that no search asked for). Choose the next action:

- `search`: `titles` are 1 to 5 job titles or title phrases to look for next. A posting is found when its title contains one of them, so a short phrase finds more than a long one. Learn from `other_titles`: companies often name the candidate's work differently. `skills` are 0 to 3 skills from `candidate`, matched against descriptions.
- `finish`: when no other title is likely to find work this candidate would want.

Never repeat a title already searched. Stay in the candidate's own field and level. `reason` is one short sentence saying what in the results led to this choice."""


class NextSearch(BaseModel):
    action: Literal["search", "finish"]
    titles: list[str] = Field(max_length=5)
    skills: list[str] = Field(max_length=3)
    reason: str = Field(max_length=300)


class Search(BaseModel):
    """One search of a run, as the dashboard shows it."""

    titles: list[str]
    skills: list[str]
    reason: str
    fetched: int = 0
    matched: int = 0
    new: int = 0


async def search_until(
    goal: int,
    sources: list[dict[str, Any]],
    targets: Filters,
    on_result: Callable[[str, dict[str, Any]], None],
    on_search: Callable[[Search], None],
) -> str:
    """Search until `goal` new jobs are stored, and say why it stopped. `on_search` hears
    each search as it starts; its counts are filled in once it is over."""
    profile = await client.get_profile()
    allowed = _own_skills(profile, targets)
    done: list[Search] = []
    others: dict[str, None] = {}
    found = 0
    search = Search(titles=targets.titles, skills=targets.skills, reason="Your Search targets.")

    while True:
        on_search(search)
        filters = targets.model_copy(update={"titles": search.titles, "skills": search.skills})
        results = await scrape.run_all(
            sources, filters, on_result=on_result, limit=goal - found, expire=not done
        )
        for _, result in results:
            search.fetched += result.get("fetched", 0)
            search.matched += result.get("matched", 0)
            search.new += result.get("new", 0)
            others.update(dict.fromkeys(result.get("otherTitles", [])))
        done.append(search)
        found += search.new

        if found >= goal:
            return f"Found the {goal} new jobs you asked for."
        if all(result.get("error") for _, result in results):
            return "No company's career site answered."
        if len(done) >= MAX_SEARCHES:
            return f"Stopped after {MAX_SEARCHES} searches, the most one run may make."

        try:
            move = await generate(
                NextSearch,
                search_prompt(profile, done, list(others), goal - found),
                system=SEARCH_SYSTEM,
                max_tokens=SEARCH_REPLY,
                version=SEARCH_VERSION,
            )
        except (GenerationError, httpx.HTTPError) as error:
            # What the searches so far stored is kept, so this ends the run, not fails it.
            logger.warning("the search agent could not choose a next search: %s", error)
            return "The model could not choose another search, so the run ended here."
        if move.action == "finish":
            return move.reason.strip() or "The agent found nothing else worth searching."
        following = _checked(move, done, allowed)
        if following is None:
            return "The agent had no new search to try."
        search = following


def search_prompt(
    profile: dict[str, Any], done: list[Search], others: list[str], wanted: int
) -> str:
    tried = "\n".join(
        f"- titles: {', '.join(s.titles)}; skills: {', '.join(s.skills) or 'none'}; "
        f"listings seen {s.fetched}, matched {s.matched}, new {s.new}"
        for s in done
    )
    seen = "\n".join(title[:70] for title in others[-OTHER_TITLES_SHOWN:])
    return "\n\n".join(
        [
            as_document("candidate", _candidate(profile)),
            as_document("searches", tried[:PROFILE_CHARS]),
            as_document("other_titles", seen or "(none)"),
            f"{wanted} more new jobs are wanted. What next?",
        ]
    )


def _candidate(profile: dict[str, Any]) -> str:
    roles = [str(job.get("title", "")) for job in profile.get("work") or []]
    return (
        f"Current role: {profile.get('role') or ''}\n"
        f"Roles held: {', '.join(dict.fromkeys(roles))}\n"
        f"Skills: {', '.join(_profile_skills(profile))}"
    )[:PROFILE_CHARS]


def _profile_skills(profile: dict[str, Any]) -> list[str]:
    return [item for group in profile.get("skill") or [] for item in group.get("items") or []]


def _own_skills(profile: dict[str, Any], targets: Filters) -> dict[str, str]:
    return {flatten(skill): skill for skill in [*_profile_skills(profile), *targets.skills]}


def _checked(move: NextSearch, done: list[Search], allowed: dict[str, str]) -> Search | None:
    """The model's choice with everything it may not search for taken out, or None when
    that leaves nothing new."""
    searched = {slug(title) for search in done for title in search.titles}
    searched_skills = {flatten(skill) for search in done for skill in search.skills}
    titles: dict[str, str] = {}
    for title in move.titles:
        cleaned = " ".join(title.split())[:80]
        key = slug(cleaned)
        if key and key not in searched and not set(key.split("-")) <= GENERIC_TITLES:
            titles.setdefault(key, cleaned)
    skills = {
        flatten(skill): allowed[flatten(skill)]
        for skill in move.skills
        if flatten(skill) in allowed and flatten(skill) not in searched_skills
    }
    if not titles and not skills:
        return None
    return Search(
        titles=list(titles.values()), skills=list(skills.values()), reason=move.reason.strip()
    )
