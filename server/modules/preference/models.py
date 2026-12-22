from datetime import UTC, datetime
from typing import Literal

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from modules.job import known_country, location_entries, location_targets

WorkMode = Literal["on_site", "hybrid", "remote"]

# What discovery looks for before anything is saved. The same defaults as the AI
# tier's SCRAPE_* fallbacks, so an unsaved account scrapes exactly what it is shown.
DEFAULT_ROLES = ["AI", "GenAI", "Generative", "LLM", "Agentic", "Machine Learning", "ML"]
DEFAULT_LOCATIONS = ["India"]

MAX_TERMS = 30
MAX_TERM_CHARS = 60
MAX_COUNTRIES = 20
MAX_DEAL_BREAKERS = 20


def _clean(terms: list[str]) -> list[str]:
    """Trimmed, blanks dropped, and repeats removed ignoring case — "LLM" and "llm"
    match the same titles, so keeping both would only make the run search twice."""
    kept: list[str] = []
    seen: set[str] = set()
    for term in terms:
        term = term.strip()
        if term and term.lower() not in seen:
            seen.add(term.lower())
            kept.append(term)
    return kept


def _countries(names: list[str]) -> list[str]:
    """Canonical country names, so the eligibility gate compares them with a job's
    country exactly. A name that is no country is refused rather than kept: a typo
    would quietly gate every job in the country meant."""
    kept: list[str] = []
    for name in _clean(names):
        country = known_country(name)
        if country is None:
            raise ValueError(f"{name!r} is not a country")
        if country not in kept:
            kept.append(country)
    return kept


class PreferenceFields(BaseModel):
    """The whole Search targets form. A full replace: an omitted field means cleared."""

    # Matched against posting titles, as whole words.
    roles: list[str] = Field(min_length=1, max_length=MAX_TERMS)
    # Matched against the posting's description, as whole words: a posting is kept when
    # its title has a role OR its description names a skill. Optional.
    skills: list[str] = Field(default_factory=list, max_length=MAX_TERMS)
    locations: list[str] = Field(min_length=1, max_length=MAX_TERMS)
    # Saved, not used to filter: Workday rarely says which mode a posting is, and
    # dropping every posting that does not would drop most of them.
    workMode: WorkMode | None = None
    minExperience: int | None = Field(default=None, ge=0, le=50)
    # Work authorization, for the eligibility gate. Each is optional, and an empty one
    # gates nothing: citizenship requirements check `citizenships`; residency and
    # no-sponsorship check those plus `workCountries`; a required clearance fails only
    # when `securityClearance` is explicitly false.
    citizenships: list[str] = Field(default_factory=list, max_length=MAX_COUNTRIES)
    workCountries: list[str] = Field(default_factory=list, max_length=MAX_COUNTRIES)
    securityClearance: bool | None = None
    # Phrases that rule a posting out wherever its text says them, e.g. "on-call".
    # Matched in code as whole words against the cleaned posting; empty gates nothing.
    dealBreakers: list[str] = Field(default_factory=list, max_length=MAX_DEAL_BREAKERS)

    @field_validator("dealBreakers")
    @classmethod
    def tidy_deal_breakers(cls, terms: list[str]) -> list[str]:
        cleaned = _clean(terms)
        if any(len(term) > MAX_TERM_CHARS for term in cleaned):
            raise ValueError(f"an entry is longer than {MAX_TERM_CHARS} characters")
        return cleaned

    @field_validator("citizenships", "workCountries")
    @classmethod
    def canonical_countries(cls, names: list[str]) -> list[str]:
        return _countries(names)

    @field_validator("roles", "locations")
    @classmethod
    def tidy(cls, terms: list[str]) -> list[str]:
        cleaned = _clean(terms)
        if not cleaned:
            raise ValueError("needs at least one entry")
        if any(len(term) > MAX_TERM_CHARS for term in cleaned):
            raise ValueError(f"an entry is longer than {MAX_TERM_CHARS} characters")
        return cleaned

    @field_validator("locations")
    @classmethod
    def canonical_locations(cls, terms: list[str]) -> list[str]:
        return location_entries(terms)

    @field_validator("skills")
    @classmethod
    def tidy_skills(cls, terms: list[str]) -> list[str]:
        cleaned = _clean(terms)
        if any(len(term) > MAX_TERM_CHARS for term in cleaned):
            raise ValueError(f"an entry is longer than {MAX_TERM_CHARS} characters")
        return cleaned


class Preference(Document):
    userId: PydanticObjectId
    roles: list[str] = Field(default_factory=lambda: list(DEFAULT_ROLES))
    skills: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=lambda: list(DEFAULT_LOCATIONS))
    workMode: WorkMode | None = None
    minExperience: int | None = None
    citizenships: list[str] = Field(default_factory=list)
    workCountries: list[str] = Field(default_factory=list)
    securityClearance: bool | None = None
    dealBreakers: list[str] = Field(default_factory=list)
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))
    # Null until the first save, which is how the screen tells defaults from choices.
    updatedAt: datetime | None = None

    class Settings:
        name = "preferences"
        indexes = [pymongo.IndexModel([("userId", pymongo.ASCENDING)], unique=True)]


class PreferenceRead(BaseModel):
    """No `id`: there is one per user and nothing addresses it by id."""

    # A response always carries every field, defaults included.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    roles: list[str]
    skills: list[str] = Field(default_factory=list)
    locations: list[str]
    workMode: WorkMode | None = None
    minExperience: int | None = None
    citizenships: list[str] = Field(default_factory=list)
    workCountries: list[str] = Field(default_factory=list)
    securityClearance: bool | None = None
    dealBreakers: list[str] = Field(default_factory=list)
    updatedAt: datetime | None = None

    # Saved before cities carried their country, a bare "Bengaluru" reads as "Bengaluru, IN".
    @field_validator("locations")
    @classmethod
    def canonical_locations(cls, terms: list[str]) -> list[str]:
        return location_entries(terms)

    # What the AI tier filters by, so it needs no location table of its own.
    @computed_field
    @property
    def locationCountries(self) -> list[str]:
        return location_targets(self.locations)[0]

    @computed_field
    @property
    def locationTerms(self) -> list[str]:
        return location_targets(self.locations)[1]
