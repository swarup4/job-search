"""The company research agent: a few sourced facts about an employer before an interview.

The model picks what to read next, a Wikipedia page or the job posting, copies out facts
worth knowing, and stops when it has enough. Code does the fetching and the checking:

| guard | rule                                                                      |
|-------|---------------------------------------------------------------------------|
| fact  | a sentence copied verbatim from the page just read, or it is dropped       |
| page  | a Wikipedia title sharing a word with the company's name, never a URL      |
| input | company, job title and posting only: no profile, so none can leave         |

Wikipedia's robots.txt closes its search, so the agent finds a page by its title.
"""

from __future__ import annotations

import logging
import re
from html import unescape
from typing import Any, Literal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field

from agents.evidence import flatten, slug, verified_span
from config.llm import UNTRUSTED_RULE, GenerationError, as_document, generate
from mcp_servers import jobpilot_api
from sources.http import Fetcher, RobotsDisallowed

logger = logging.getLogger(__name__)

RESEARCH_VERSION = 1
MAX_STEPS = 4
MAX_FACTS = 6
RESEARCH_REPLY = 1_024
# One tool result: `llm.TOOL_RESULT_TOKENS` at three characters a token.
PAGE_CHARS = 3_000
WIKIPEDIA = "https://en.wikipedia.org/wiki/"

# Words many companies share, so a title matching only on one is not this company.
COMMON_WORDS = {
    "and", "co", "company", "consulting", "corp", "corporation", "global", "group", "inc",
    "india", "international", "limited", "llc", "llp", "ltd", "of", "plc", "private", "pvt",
    "services", "software", "solutions", "systems", "technologies", "technology", "the",
}  # fmt: skip

RESEARCH_SYSTEM = f"""You research one company so a candidate can prepare for an interview there.

{UNTRUSTED_RULE}

You are given `job` (the title and company), `progress` (what was read and which facts are kept) and `page` (the text just read). Reply with:

- `facts`: 0 to 3 sentences copied VERBATIM from `page` that help in an interview: what the company does, its products, size, or a recent change. Whole sentences, unchanged. Empty when `page` is about something else with a similar name, or has nothing new.
- `action`: what to do next.
  - `read_page`: read the Wikipedia page titled `title`. Use it when the last title was missing or was the wrong subject, for example "Zoom Communications" instead of "Zoom". The title must contain the company's name.
  - `read_posting`: read this job's own posting. Use it when Wikipedia has no page for the company.
  - `finish`: when there are enough facts, or nothing is left to try.
- `title`: the page title for `read_page`, otherwise empty."""


class ResearchMove(BaseModel):
    facts: list[str] = Field(max_length=3)
    action: Literal["read_page", "read_posting", "finish"]
    title: str = Field(max_length=100)


class Fact(BaseModel):
    fact: str
    source: str
    url: str


class Research(BaseModel):
    facts: list[Fact] = []
    # Why there is nothing, or less than expected, for the page to show.
    note: str | None = None


async def research_company(job: dict[str, Any]) -> Research:
    """Never raises for a page or the model: a pack without research is still a pack."""
    company = (job.get("company") or "").strip()
    if not company:
        return Research(note="This job names no company to research.")

    facts: dict[str, Fact] = {}
    log: list[str] = []
    read: set[str] = set()
    action, title = "read_page", company
    try:
        async with Fetcher() as http:
            for _ in range(MAX_STEPS):
                key = "posting" if action == "read_posting" else slug(title)
                if key in read:
                    break
                read.add(key)
                if action == "read_posting":
                    source, url, text = await _posting(job)
                elif _names(company, title):
                    source, url, text = await _wikipedia(http, title)
                else:
                    source, url, text = title, "", ""
                    log.append(f'refused "{title}": the title must contain the company\'s name')
                if url:
                    log.append(f"read {source}" if text else f"{source}: nothing there")

                move = await generate(
                    ResearchMove,
                    research_prompt(job, log, list(facts.values()), text),
                    system=RESEARCH_SYSTEM,
                    max_tokens=RESEARCH_REPLY,
                    version=RESEARCH_VERSION,
                )
                flat = flatten(text)
                for sentence in move.facts:
                    span = verified_span(sentence, flat)
                    if span and len(span) <= 400 and len(facts) < MAX_FACTS:
                        facts.setdefault(flatten(span), Fact(fact=span, source=source, url=url))
                if move.action == "finish" or len(facts) >= MAX_FACTS:
                    break
                action, title = move.action, " ".join(move.title.split())
    except (GenerationError, httpx.HTTPError) as error:
        logger.warning("company research for %s stopped: %s", company, error)
        return Research(facts=list(facts.values()), note="Company research stopped early.")
    if not facts:
        return Research(note=f"No facts about {company} could be confirmed from a source.")
    return Research(facts=list(facts.values()))


def research_prompt(job: dict[str, Any], log: list[str], facts: list[Fact], text: str) -> str:
    kept = "\n".join(f"kept: {fact.fact[:200]}" for fact in facts)
    return "\n\n".join(
        [
            as_document("job", f"{job.get('title', '')} at {job.get('company', '')}"[:400]),
            as_document("progress", "\n".join([*log, kept]).strip() or "(nothing yet)"),
            as_document("page", text[:PAGE_CHARS] or "(no text)"),
        ]
    )


def _names(company: str, title: str) -> bool:
    """The title names this company. It keeps a page's own text from steering the agent
    to an unrelated page, and anything but a company name out of the request."""
    if slug(company) == slug(title):
        return True
    own = {word for word in slug(company).split("-") if len(word) > 1} - COMMON_WORDS
    return bool(own & set(slug(title).split("-")))


async def _wikipedia(http: Fetcher, title: str) -> tuple[str, str, str]:
    url = WIKIPEDIA + quote(title.replace(" ", "_"), safe="")
    source = f"Wikipedia: {title}"
    try:
        return source, url, page_text(await http.get_text(url))
    except (httpx.HTTPError, RobotsDisallowed) as error:
        logger.info("%s not read: %s", source, error)
        return source, url, ""


async def _posting(job: dict[str, Any]) -> tuple[str, str, str]:
    description = await jobpilot_api.get_description_for_job(job["id"])
    if description is None:
        return "The job posting", "", ""
    return "The job posting", description["url"], description["jdText"][:PAGE_CHARS]


def page_text(html: str) -> str:
    """An article's paragraphs, and its list items when it is mostly a list, as a
    disambiguation page is."""
    html = re.sub(r"<(sup|style|script)\b.*?</\1>", "", html, flags=re.DOTALL)

    def blocks(tag: str) -> str:
        found = re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, flags=re.DOTALL)
        lines = (" ".join(unescape(re.sub(r"<[^>]+>", "", block)).split()) for block in found)
        return "\n".join(line for line in lines if line)

    text = blocks("p")
    if len(text) < 500:
        text = f"{text}\n{blocks('li')}"
    return text.strip()[:PAGE_CHARS]
