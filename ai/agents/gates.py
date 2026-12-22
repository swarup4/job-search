"""Pass/fail checks on a posting, made in code before any model compares it. (CE-12)

A posting in the wrong country, in a work mode the user ruled out, or pitched below the
experience they are looking for is not worth a comparison call — and the answer is not
a judgement, so a model has no business making it. Each gate compares what the posting
*states* with the user's saved Search targets:

| gate       | posting                              | fails when                          |
|------------|--------------------------------------|-------------------------------------|
| location   | its location, country and cities     | its country is known and it names   |
|            |                                      | none of your locations              |
| eligibility| the brief's authorization statements | it requires a citizenship, residency|
|            | and the job's country                | or clearance you don't hold, or     |
|            |                                      | won't sponsor where you need it     |
| deal-breaker| the cleaned posting text            | it names one of your deal-breakers, |
|            |                                      | as a whole word                     |
| language   | the brief's required languages       | it requires one your profile does   |
|            |                                      | not list                            |
| work mode  | the mode the brief or the board gave | it differs from the one you saved   |
| experience | the brief's minimum years            | it is below your minimum            |

Silence passes. A posting that does not say where it is, how it works or how many
years it wants is compared as before: a gate may only fail a posting on something the
posting said, never on something it left out. An empty preference gates nothing.

Work authorization is the one place silence is not taken as a pass. A posting in a
country you can't work in without sponsorship that says nothing about sponsorship is
compared, but carries an "unverified" risk (`authorization_unverified`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Protocol

from agents.evidence import flatten, occurrences, sentence_with

MODE_NAMES = {"on_site": "on-site", "hybrid": "hybrid", "remote": "remote"}


# Requirements that turn on whether you may work in the job's country at all.
WORK_RIGHT_KINDS = ("citizenship", "permanent_residency", "no_sponsorship")


class Statement(Protocol):
    kind: str
    evidence: str


class Spoken(Protocol):
    name: str
    level: str | None
    evidence: str


class Constraints(Protocol):
    """The part of a brief the gates read."""

    minYears: int | None
    workMode: str | None
    authorization: Sequence[Statement]
    languages: Sequence[Spoken]


# A posting's level word, and a profile's level, on one scale. A word not listed here
# is not compared: guessing what "good" means would raise flags nobody can act on.
LEVELS = {
    "basic": 1, "elementary": 1, "a1": 1, "a2": 1,
    "conversational": 2, "intermediate": 2, "b1": 2,
    "professional": 3, "working": 3, "business": 3, "b2": 3,
    "fluent": 4, "advanced": 4, "excellent": 4, "proficient": 4, "c1": 4,
    "native": 5, "mother tongue": 5, "bilingual": 5, "c2": 5,
}  # fmt: skip


@dataclass(frozen=True)
class Gate:
    """Why a posting was not compared. Shown to the user as the match's one risk."""

    key: str
    title: str
    detail: str


def check_gates(
    brief: Constraints,
    job: dict[str, Any],
    preferences: dict[str, Any] | None,
    posting: str = "",
    languages: Sequence[dict[str, Any]] = (),
) -> Gate | None:
    """The first gate the posting fails, or None when it passes them all. `posting` is
    the cleaned text, so a deal-breaker hidden from the reader cannot trigger."""
    preferences = preferences or {}
    return (
        _location(
            job,
            preferences.get("locationTerms") or preferences.get("locations") or [],
            preferences.get("locations") or [],
        )
        or _eligibility(brief.authorization, job.get("country"), preferences)
        or _deal_breaker(posting, preferences.get("dealBreakers") or [])
        or _language(brief.languages, languages)
        or _work_mode(brief.workMode or job.get("workMode"), preferences.get("workMode"))
        or _experience(brief.minYears, preferences.get("minExperience"))
    )


def _location(job: dict[str, Any], wanted: list[str], shown: list[str]) -> Gate | None:
    place = ", ".join(
        part
        for part in [job.get("location") or "", job.get("country") or "", *job.get("cities", [])]
        if part
    )
    flat = flatten(place)
    # A posting whose country could not be read is not failed on its city alone: a
    # search target of "India" says nothing about a bare "Whitefield".
    if not flat or not wanted or not job.get("country"):
        return None
    if any(occurrences(term, flat) for term in wanted if term.strip()):
        return None
    return Gate(
        key="gate-location",
        title="Outside your locations",
        detail=(
            f"The posting is in {(job.get('location') or place)[:80]}; your search targets "
            f"are {', '.join(shown)[:120]}. It was not compared with your profile."
        ),
    )


def authorization_unverified(
    brief: Constraints, job: dict[str, Any], preferences: dict[str, Any] | None
) -> Gate | None:
    """A risk, not a gate: what eligibility could not settle, for a posting it let through.
    Either the posting is somewhere you can't work without sponsorship and says nothing
    about it, or it states a requirement but its country couldn't be read."""
    preferences = preferences or {}
    citizenships = preferences.get("citizenships") or []
    work = [*citizenships, *(preferences.get("workCountries") or [])]
    country = job.get("country")
    stated = [rule for rule in brief.authorization if rule.kind in WORK_RIGHT_KINDS]

    if country is None:
        if stated and work:
            return Gate(
                key="risk-authorization-unverified",
                title="Work authorization not checked",
                detail=(
                    f'The posting says "{_quote(stated[0])}", but its country could not be '
                    "read, so it was not checked against your work authorization."
                ),
            )
        return None

    if not work or _names(country, work) or stated:
        return None
    return Gate(
        key="risk-authorization-unverified",
        title="Work authorization not stated",
        detail=(
            f"The posting is in {country}, which your search targets don't list as a country "
            "you can work in, and it says nothing about visa sponsorship. Check before applying."
        ),
    )


def _eligibility(
    rules: Sequence[Statement], country: str | None, preferences: dict[str, Any]
) -> Gate | None:
    citizenships = preferences.get("citizenships") or []
    # A citizen of a country may work there without sponsorship.
    work = [*citizenships, *(preferences.get("workCountries") or [])]
    clearance = preferences.get("securityClearance")

    for rule in rules:
        if rule.kind == "security_clearance" and clearance is False:
            return _ineligible(
                "Needs a security clearance", rule, "your search targets say you hold none"
            )
        if (
            rule.kind == "citizenship"
            and citizenships
            and country
            and not _names(country, citizenships)
        ):
            return _ineligible(
                f"Needs {country} citizenship",
                rule,
                f"your citizenship is {', '.join(citizenships)}",
            )
        if (
            rule.kind in ("permanent_residency", "no_sponsorship")
            and work
            and country
            and not _names(country, work)
        ):
            return _ineligible(
                f"Needs the right to work in {country}",
                rule,
                f"your search targets list {', '.join(work)} as where you can work",
            )
    return None


def language_level(brief: Constraints, languages: Sequence[dict[str, Any]]) -> Gate | None:
    """A risk, not a gate: a language you speak, asked for at a level above yours."""
    yours = {flatten(item["name"]): item.get("level") for item in languages}
    for rule in brief.languages:
        wanted = LEVELS.get(flatten(rule.level or ""))
        have = LEVELS.get(yours.get(flatten(rule.name)) or "")
        if wanted is not None and have is not None and wanted > have:
            return Gate(
                key="risk-language-level",
                title=f"{rule.name} level may fall short",
                detail=(
                    f'The posting says "{rule.evidence[:160]}"; your profile lists {rule.name} as '
                    f"{yours[flatten(rule.name)]}."
                ),
            )
    return None


def _language(rules: Sequence[Spoken], languages: Sequence[dict[str, Any]]) -> Gate | None:
    if not languages:
        return None
    spoken = {flatten(item["name"]) for item in languages}
    for rule in rules:
        if flatten(rule.name) not in spoken:
            return Gate(
                key="gate-language",
                title=f"Needs {rule.name}",
                detail=(
                    f'The posting says "{rule.evidence[:160]}"; your profile does not list '
                    f"{rule.name}. It was not compared with your profile."
                ),
            )
    return None


def _deal_breaker(posting: str, terms: list[str]) -> Gate | None:
    flat = flatten(posting)
    if not flat:
        return None
    for term in terms:
        if term.strip() and occurrences(term, flat):
            line = sentence_with(term, posting) or term
            return Gate(
                key="gate-deal-breaker",
                title=f"Deal-breaker: {term}"[:80],
                detail=(
                    f'The posting says "{line[:160]}", which names your deal-breaker '
                    f'"{term}". It was not compared with your profile.'
                ),
            )
    return None


def _ineligible(title: str, rule: Statement, yours: str) -> Gate:
    return Gate(
        key="gate-eligibility",
        title=title,
        detail=f'The posting says "{_quote(rule)}"; {yours}. It was not compared with your profile.',
    )


def _names(country: str, terms: list[str]) -> bool:
    flat = flatten(country)
    return any(occurrences(term, flat) for term in terms if term.strip())


def _quote(rule: Statement) -> str:
    return rule.evidence if len(rule.evidence) <= 160 else rule.evidence[:157] + "…"


def _work_mode(stated: str | None, wanted: str | None) -> Gate | None:
    if not stated or not wanted or stated == wanted:
        return None
    return Gate(
        key="gate-work-mode",
        title="Not your work mode",
        detail=(
            f"The posting is {MODE_NAMES.get(stated, stated)}; your search targets ask for "
            f"{MODE_NAMES.get(wanted, wanted)}. It was not compared with your profile."
        ),
    )


def _experience(stated: int | None, wanted: int | None) -> Gate | None:
    if stated is None or wanted is None or stated >= wanted:
        return None
    return Gate(
        key="gate-experience",
        title="Below your experience level",
        detail=(
            f"The posting asks for {stated}+ years; your search targets start at {wanted}. "
            "It was not compared with your profile."
        ),
    )


if __name__ == "__main__":
    print(
        check_gates(
            SimpleNamespace(
                minYears=12,
                workMode="hybrid",
                authorization=[
                    SimpleNamespace(kind="security_clearance", evidence="Active clearance required")
                ],
                languages=[],
            ),
            {"location": "Austin, TX", "country": "United States", "cities": ["Austin"]},
            {"locations": ["United States"], "workMode": "hybrid", "securityClearance": False},
        )
    )
