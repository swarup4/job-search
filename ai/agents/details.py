"""The facts a listing shows beside its title, and the check each one passes.

Experience, salary, work mode and job type are read by whichever call reads the
posting — the brief for a scraped job, the parse for a captured page — and verified
here the same way for both: the model proposes, the page decides. A figure not in the
posting verbatim is dropped, and a work mode or job type needs a word that says so.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel

from agents.evidence import flatten, occurrences

WorkMode = Literal["on_site", "hybrid", "remote"]
JobType = Literal["full_time", "contract", "part_time", "internship"]

# The job fields these land in, in the order the listing shows them.
DETAIL_FIELDS = ("experienceBand", "salaryText", "workMode", "jobType", "deadlineAt")
# The server's caps on the two free-text fields (server/modules/job/models.py): a
# posting's sentence can run longer, and the server refuses the whole write over one.
MAX_EXPERIENCE = 60
MAX_SALARY = 80

# Words that have to appear in the posting before a work mode or job type is believed.
MODE_WORDS = {
    "remote": r"\bremote\b|work from home|\bwfh\b",
    "hybrid": r"\bhybrid\b",
    "on_site": r"\bon[- ]?site\b|\bin[- ]office\b|work from office|\bwfo\b",
}
MONTHS = {
    name: number
    for number, names in enumerate(
        [
            ("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
            ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
            ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for name in names
}  # fmt: skip
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
# "15 December 2026", "15th Dec, 2026", "December 15, 2026", "2026-12-15". Never
# "12/11/2026": whether that is December or November is a guess.
_DAY_MONTH = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})\.?,?\s+(\d{{4}})\b", re.IGNORECASE
)
_MONTH_DAY = re.compile(
    rf"\b({_MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.IGNORECASE
)
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

TYPE_WORDS = {
    "full_time": r"\bfull[- ]time\b|\bpermanent\b",
    "part_time": r"\bpart[- ]time\b",
    "contract": r"\bcontract(or|ual)?\b|\bfixed[- ]term\b",
    "internship": r"\bintern(ship)?\b",
}


class JobDetails(BaseModel):
    experience: str | None = None
    salary: str | None = None
    workMode: WorkMode | None = None
    jobType: JobType | None = None
    # The posting's own sentence. It reaches the job only as a date it states plainly.
    deadline: str | None = None

    def as_job_fields(self) -> dict[str, str]:
        """The stated details under the names the job row stores them by."""
        day = parse_deadline(self.deadline)
        fields = {
            "experienceBand": clip(self.experience, MAX_EXPERIENCE),
            "salaryText": clip(self.salary, MAX_SALARY),
            "workMode": self.workMode,
            "jobType": self.jobType,
            "deadlineAt": day.isoformat() if day else None,
        }
        return {name: value for name, value in fields.items() if value is not None}


def clip(text: str | None, limit: int) -> str | None:
    """`text` cut at the last word that fits in `limit` characters, ending in "…"."""
    if text is None or len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if text[limit - 1] != " " and " " in cut:
        cut = cut[: cut.rindex(" ")]
    return cut.rstrip(" ,;:-") + "…"


def verify_details(proposed: JobDetails, text: str) -> JobDetails:
    flat = flatten(text)
    return JobDetails(
        experience=proposed.experience if _verbatim(proposed.experience, flat) else None,
        salary=proposed.salary if _verbatim(proposed.salary, flat) else None,
        workMode=proposed.workMode if _said(MODE_WORDS, proposed.workMode, text) else None,
        jobType=proposed.jobType if _said(TYPE_WORDS, proposed.jobType, text) else None,
        deadline=proposed.deadline if _verbatim(proposed.deadline, flat) else None,
    )


def parse_deadline(text: str | None) -> date | None:
    """The one date a deadline sentence states unambiguously, or None."""
    if not text:
        return None
    if found := _ISO.search(text):
        year, month, day = (int(part) for part in found.groups())
    elif found := _DAY_MONTH.search(text):
        day, month, year = int(found[1]), MONTHS[found[2].lower()], int(found[3])
    elif found := _MONTH_DAY.search(text):
        month, day, year = MONTHS[found[1].lower()], int(found[2]), int(found[3])
    else:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


# Below this a "verbatim" value proves nothing: "5" sits in "50 employees", "10" in a
# phone number. A real band or salary ("5+ years", "40 LPA") is longer.
MIN_VERBATIM = 3


def _verbatim(value: str | None, flat_text: str) -> bool:
    """Stated in the text as whole words, and long enough for that to mean something."""
    return (
        value is not None
        and len(flatten(value)) >= MIN_VERBATIM
        and occurrences(value, flat_text) > 0
    )


def _said(words: dict[str, str], value: str | None, text: str) -> bool:
    return value is not None and re.search(words[value], text, re.IGNORECASE) is not None


if __name__ == "__main__":
    print(
        verify_details(
            JobDetails(experience="6-10 years", salary="40 LPA", workMode="hybrid"),
            "We need 6-10 years of experience. Hybrid, Bengaluru.",
        )
    )
    print(parse_deadline("Applications close on 15th December, 2026."))
