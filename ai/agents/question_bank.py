"""Interview questions people have already published, for the prep pack.

A short list of repositories picked by hand for their licence and their answers. Whole files
are downloaded and reused for a week, so GitHub never sees which job is being prepared.

| part            | from                                                                  |
|-----------------|-----------------------------------------------------------------------|
| topic questions | `SOURCES`: question lists whose answers are shown as published, cut to |
|                 | fit; `PRIMER`: sections of the System Design Primer                    |
| web search      | pages Tavily finds for a skill no list covers, when TAVILY_API_KEY is  |
|                 | set. Only the skill's name is sent: no company, job or profile         |
| Glassdoor       | questions candidates reported at the company, through the same search. |
|                 | Only the company's name is sent                                        |
| company list    | `REPORTED`: titles candidates reported, with a link and no answer      |

None of this text is put in a prompt: it goes to the page as it is, under its source.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import textwrap
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from itertools import zip_longest
from typing import Any, NamedTuple
from urllib.parse import urlsplit

import httpx

import config  # noqa: F401 — imported for its .env load
from agents.evidence import flatten, occurrences, slug
from agents.research import COMMON_WORDS
from config.paths import QUESTION_BANK_DIR
from sources.http import Fetcher, RobotsDisallowed

logger = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY", "")
# A basic search costs one credit however many pages it returns.
WEB_PAGES = 5
GLASSDOOR = ["glassdoor.com", "glassdoor.co.in"]

KEEP_SECONDS = 7 * 24 * 3600
ANSWER_CHARS = 1_500
PER_TOPIC = 6
PER_COMPANY = 10
# Fewer matches than this and the model writes the topic instead.
FEWEST = 3
# The early part of a list is the common ground; the picks are spread over this much of it.
SPREAD_OVER = 42


class Source(NamedTuple):
    repo: str
    path: str
    licence: str
    # What a requirement must name for the whole list to be about it.
    covers: str


_AI = ("ombharatiya/AI-Engineer-Interview-Questions", "MIT")


def _ai(folder: str, covers: str) -> Source:
    return Source(_AI[0], f"{folder}/questions.md", _AI[1], covers)


# First match wins, so the narrower subjects come first.
SOURCES = [
    Source("sudheerj/reactjs-interview-questions", "README.md", "MIT", "react|reactjs|redux"),
    Source("learning-zone/typescript-basics", "README.md", "MIT", "typescript"),
    Source(
        "Gauthamjm007/Backend-NodeJS-Golang-Interview_QA",
        "README.md",
        "MIT",
        "node|nodejs|node-js|express|expressjs|express-js",
    ),
    Source(
        "PragatiVerma18/DRF-Interview-Prep",
        "README.md",
        "MIT",
        "rest-api|restful-api|rest|restful|django|drf|api-design|api-development|jwt",
    ),
    _ai("04-rag-and-retrieval", "rag|retrieval|embedding|vector|semantic-search"),
    _ai("06-agents-and-tool-use", "agent|agentic|multi-agent|mcp|tool-use|function-calling"),
    _ai("05-fine-tuning-and-alignment", "fine-tuning|finetuning|lora|rlhf"),
    _ai("03-prompt-engineering-and-context", "prompt|prompting|context-engineering"),
    _ai("09-safety-security-and-responsible-ai", "guardrail|ai-safety|responsible-ai|ai-governance"),
    _ai("07-evaluation-and-observability", "llm-evaluation|ai-evaluation|ai-observability|llm-observability|evals"),
    _ai("08-inference-and-production", "llmops|model-serving|model-deployment|llm-inference|model-inference"),
    _ai("10-multimodal", "multimodal|voice-ai|speech"),
    _ai("02-llm-fundamentals", "llm|large-language-model|genai|gen-ai|generative-ai"),
    Source(
        "alexeygrigorev/data-science-interviews",
        "theory.md",
        "CC BY 4.0",
        "machine-learning|ml|data-science|statistic",
    ),
    _ai("01-ml-and-dl-foundations", "deep-learning|neural-network|transformer"),
]  # fmt: skip

PRIMER_REPO = "donnemartin/system-design-primer"
# The primer explains subjects rather than asking questions, so the question is ours.
PRIMER: dict[str, dict[str, str]] = {
    "Scaling and reliability": {
        "Performance vs scalability": "What is the difference between performance and scalability?",
        "CAP theorem": "What does the CAP theorem force you to choose between?",
        "Fail-over": "How do active-passive and active-active fail-over differ?",
        "Load balancer": "What does a load balancer do, and what does it cost you?",
        "Eventual consistency": "When is eventual consistency good enough?",
        "Message queues": "When would you put a message queue between two services?",
    },
    "Databases and caching": {
        "Sharding": "What is sharding, and what does it make harder?",
        "Denormalization": "When would you denormalize a database?",
        "SQL or NoSQL": "How do you choose between SQL and NoSQL?",
        "Cache-aside": "How does the cache-aside pattern work, and where does it fall short?",
        "Write-through": "How does a write-through cache differ from cache-aside?",
        "Master-slave replication": "How does master-slave replication work, and what are its risks?",
    },
}
PRIMER_SOURCE = Source(PRIMER_REPO, "README.md", "CC BY 4.0", "")

REPORTED = Source(
    "kevin-2023-code/Tech-Interview-Questions", "data/questions.jsonl", "CC BY 4.0", ""
)
REPORTED_CREDIT = "TrueInterview, CC BY 4.0"
FORMATS = {
    "algorithm": "Coding",
    "sql": "SQL",
    "ai-coding": "Coding with an AI assistant",
    "debugging": "Debugging",
    "object-oriented-programming": "Object-oriented design",
    "cs-fundamentals": "Computer science fundamentals",
    "machine-learning": "Machine learning",
    "system-design": "System design",
}
CODING = {"algorithm", "sql", "ai-coding", "debugging"}
CONCEPTS = {"object-oriented-programming", "cs-fundamentals", "machine-learning"}
ROUNDS = {
    "oa": "online assessment",
    "phone-screen": "phone screen",
    "onsite": "onsite",
    "take-home": "take-home task",
}

_QUESTION = re.compile(
    r"^(?:\d+\.\s+#{2,4}\s+|#{2,4}\s+(?=\d+\.\s)|#{2,4}\s+Q\.\s+|\*\*(?=[^*]*\?))(?P<text>.+)$"
)
# "Q3.", "12)" or "Question 4:" before a question.
_LISTED = re.compile(r"^(?:Q(?:uestion)?\s*)?#?\d*\s*[.):-]+\s*", re.IGNORECASE)
_NUMBER = re.compile(r"^\d+\.\s+")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_TAG = re.compile(
    r"</?(?:a|b|br|center|details|div|em|i|img|p|span|strong|sub|summary|sup)\b[^>]*>",
    re.IGNORECASE,
)
_FENCE = re.compile(r"^\s*(?:```|~~~)")


@dataclass
class Bank:
    """The files that could be read; an unreachable one is simply not here."""

    topics: list[tuple[Source, list[dict[str, str]]]] = field(default_factory=list)
    primer: str = ""
    reported: list[dict[str, Any]] = field(default_factory=list)

    def on_topic(self, topic: str, used: set[str]) -> list[dict[str, str]]:
        """Published questions about one topic, or none when too few are about it."""
        if topic in PRIMER:
            return _primer_questions(self.primer, PRIMER[topic])

        named = [
            item
            for _, items in self.topics
            for item in items
            if item["question"] not in used and _names(topic, item["question"])
        ]
        whole = next(
            (
                items
                for source, items in self.topics
                if re.search(rf"-(?:{source.covers})s?-", f"-{slug(topic)}-")
            ),
            [],
        )
        rest = [item for item in whole if item["question"] not in used and item not in named]
        rest = rest[:SPREAD_OVER]
        spread = rest[:: max(1, len(rest) // PER_TOPIC)]
        picked = [*named, *spread][:PER_TOPIC]
        return picked if len(picked) >= FEWEST else []

    def reported_at(self, company: str, stage: str) -> list[dict[str, Any]]:
        """What candidates reported being asked at this company, as topic groups. A company
        nobody reported gets the coding questions reported at the most companies."""
        if not self.reported:
            return []
        own = [
            row
            for row in self.reported
            if any(_same_company(company, at) for at in row["companies"])
        ]
        name = company[:40]
        wanted = (
            [(f"Coding questions reported at {name}", CODING),
             (f"Technical questions reported at {name}", CONCEPTS)]
            if stage == "technical"
            else [(f"System design reported at {name}", {"system-design"})]
        )  # fmt: skip
        groups = [
            {"round": stage, "topic": title, "questions": _latest(own, formats)}
            for title, formats in wanted
        ]
        if stage == "technical" and not groups[0]["questions"]:
            common = sorted(self.reported, key=lambda row: len(row["companies"]), reverse=True)
            groups[0] = {
                "round": stage,
                "topic": "Common coding questions (none reported for this company)",
                "questions": [_reported(row) for row in common if _open(row, {"algorithm"})][
                    :PER_COMPANY
                ],
            }
        return [group for group in groups if group["questions"]]


async def load_bank() -> Bank:
    """Never raises for a download: without a list, the model writes those questions."""
    sources = [*SOURCES, PRIMER_SOURCE, REPORTED]
    async with Fetcher() as http:
        *lists, primer, reported = await asyncio.gather(*(_text(http, each) for each in sources))
    return Bank(
        topics=[
            (source, questions_in(text, source))
            for source, text in zip(SOURCES, lists, strict=True)
            if text
        ],
        primer=primer,
        reported=[json.loads(line) for line in reported.splitlines() if line.strip()],
    )


async def _text(http: Fetcher, source: Source) -> str:
    kept = QUESTION_BANK_DIR / f"{source.repo}/{source.path}".replace("/", "__")
    if kept.exists() and time.time() - kept.stat().st_mtime < KEEP_SECONDS:
        return kept.read_text(encoding="utf-8")
    try:
        text = await http.get_text(
            f"https://raw.githubusercontent.com/{source.repo}/HEAD/{source.path}"
        )
    except (httpx.HTTPError, RobotsDisallowed) as error:
        logger.warning("question list %s not refreshed: %s", source.repo, error)
        return kept.read_text(encoding="utf-8") if kept.exists() else ""
    QUESTION_BANK_DIR.mkdir(parents=True, exist_ok=True)
    partial = kept.with_suffix(".partial")
    partial.write_text(text, encoding="utf-8")
    partial.replace(kept)
    return text


async def search_web(topic: str) -> list[dict[str, str]]:
    """Questions and answers from pages found for one skill. Never raises: without a key, or
    when the search fails, the model writes that topic."""

    def pick(pages: list[dict[str, Any]]) -> list[dict[str, str]]:
        lists = [questions_on_page(page.get("raw_content") or "", page["url"]) for page in pages]
        # One from each page in turn, so a single site does not fill the topic.
        turns = [item for row in zip_longest(*lists) for item in row if item]
        picked = _distinct(turns)[:PER_TOPIC]
        return picked if len(picked) >= FEWEST else []

    return await _searched(f"web__{slug(topic)}", f"{topic} interview questions and answers", pick)


async def search_glassdoor(company: str) -> list[dict[str, str]]:
    """What candidates say on Glassdoor they were asked at one company, newest first. The
    search names the company and a general role, never the job being prepared."""
    if not slug(company):
        return []

    def pick(pages: list[dict[str, Any]]) -> list[dict[str, str]]:
        words = set(slug(company).split("-"))
        words = words - COMMON_WORDS or words
        dated = [
            item
            for page in pages
            if words <= set(slug(urlsplit(page["url"]).path).split("-"))
            for item in reports_on_page(page.get("raw_content") or "", page["url"])
        ]
        dated.sort(key=lambda item: item[0], reverse=True)
        return _distinct([question for _, question in dated])[:PER_COMPANY]

    return await _searched(
        f"glassdoor__{slug(company)}",
        f"{company} software engineer interview questions",
        pick,
        include_domains=GLASSDOOR,
    )


async def _searched(
    name: str,
    query: str,
    pick: Callable[[list[dict[str, Any]]], list[dict[str, str]]],
    **options: Any,
) -> list[dict[str, str]]:
    if not TAVILY_API_KEY:
        return []
    kept = QUESTION_BANK_DIR / f"{name}.json"
    if kept.exists() and time.time() - kept.stat().st_mtime < KEEP_SECONDS:
        return json.loads(kept.read_text(encoding="utf-8"))
    try:
        async with httpx.AsyncClient(timeout=30) as http:
            response = await http.post(
                TAVILY_URL,
                headers={"Authorization": f"Bearer {TAVILY_API_KEY}"},
                json={
                    "query": query,
                    "max_results": WEB_PAGES,
                    "include_raw_content": "markdown",
                    **options,
                },
            )
            response.raise_for_status()
            pages = response.json()["results"]
    except (httpx.HTTPError, ValueError, KeyError) as error:
        logger.warning("web search for %s questions failed: %s", name, error)
        return []
    picked = pick([page for page in pages if re.match(r"https?://", page.get("url", ""))])
    # An empty result is kept too: asking again would spend another credit on it.
    QUESTION_BANK_DIR.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(picked), encoding="utf-8")
    return picked


def _distinct(items: list[dict[str, str]]) -> list[dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for item in items:
        found.setdefault(flatten(item["question"]), item)
    return list(found.values())


def reports_on_page(markdown: str, url: str) -> list[tuple[date, dict[str, str]]]:
    """Each question of a Glassdoor interview page, with the date of its report."""
    found: list[tuple[date, dict[str, str]]] = []
    for report in re.split(r"^\[?### ", markdown, flags=re.MULTILINE)[1:]:
        role = re.match(r"\[?(.+?) Interview\b", report)
        dated = re.search(r"^([A-Z][a-z]{2} \d{1,2}, \d{4})\s*$", report, re.MULTILINE)
        if not role or not dated:
            continue
        when = datetime.strptime(dated[1], "%b %d, %Y").replace(tzinfo=UTC).date()
        for asked in re.findall(
            r"^Question \d+\s*\n(.+?)(?=^\[?Answer question|^\[\d+ [Aa]nswer|^Question \d+\s*$|\Z)",
            report,
            re.MULTILINE | re.DOTALL,
        ):
            question = _plain(asked).removesuffix("read more").strip()
            if 12 <= len(question) <= 300:
                item = {
                    "question": question,
                    "answer": f"Reported by a candidate for {role[1][:80]}, {when:%b %Y}. "
                    "Glassdoor gives the question, not a checked answer.",
                    "example": "",
                    "source": "Glassdoor, found by web search",
                    "url": url,
                }
                found.append((when, item))
    return found


def questions_on_page(markdown: str, url: str) -> list[dict[str, str]]:
    """The questions a page sets as headings or in bold, each with the text under it."""
    found: list[tuple[str, list[str]]] = []
    level = 0
    body: list[str] | None = None
    fenced = False
    for line in markdown.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        heading = None if fenced else re.match(r"(#{1,6})\s|\*\*", line)
        if heading:
            depth = len(heading[1] or "") or 7
            question = _LISTED.sub("", _plain(line.lstrip("# ")))
            # "Why do interviewers ask about Docker?" is about the page, not the skill.
            on_topic = "interview" not in question.lower()
            if question.endswith("?") and on_topic and 12 <= len(question) <= 300:
                body, level = [], depth
                found.append((question, body))
                continue
            if depth <= level:
                body = None
        if body is not None:
            body.append(line)
    host = urlsplit(url).netloc.removeprefix("www.")
    return [
        {
            "question": question,
            "answer": answer,
            "example": "",
            "source": f"{host}, found by web search",
            "url": url,
        }
        for question, lines in found
        if (answer := _answer("\n".join(lines)))
    ]


def questions_in(text: str, source: Source) -> list[dict[str, str]]:
    """Every question of one list with its answer, in the list's own order."""
    found: list[tuple[str, str, list[str]]] = []
    body: list[str] | None = None
    fenced = False
    for line in text.splitlines():
        # Some lists leave a code block unclosed; "12. ### …" is never code.
        fenced = fenced and not re.match(r"\d+\.\s+###", line)
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and (match := _QUESTION.match(line)):
            heading = match["text"].strip()
            body = []
            question = _NUMBER.sub("", heading.split("**")[0] if line.startswith("**") else heading)
            anchor = "" if line.startswith("**") else f"#{_anchor(heading)}"
            found.append((_plain(question), anchor, body))
            continue
        elif not fenced and re.match(r"#{1,2}\s", line):
            body = None
        if body is not None:
            body.append(line)
    return [
        _published(question, answer, source, anchor)
        for question, anchor, lines in found
        if question and len(question) <= 300 and (answer := _answer("\n".join(lines)))
    ]


def _primer_questions(text: str, wanted: dict[str, str]) -> list[dict[str, str]]:
    lines = text.splitlines()
    sections: dict[str, str] = {}
    for at, line in enumerate(lines):
        match = _HEADING.match(line)
        if not match or match[2] not in wanted or match[2] in sections:
            continue
        body: list[str] = []
        for following in lines[at + 1 :]:
            heading = _HEADING.match(following)
            if heading and (len(heading[1]) <= len(match[1]) or "further reading" in heading[2]):
                break
            body.append(f"**{heading[2]}**" if heading else following)
        sections[match[2]] = _answer("\n".join(body))
    return [
        _published(question, sections[title], PRIMER_SOURCE, f"#{_anchor(title)}")
        for title, question in wanted.items()
        if sections.get(title)
    ]


def _published(question: str, answer: str, source: Source, anchor: str) -> dict[str, str]:
    return {
        "question": question,
        "answer": answer,
        "example": "",
        "source": f"{source.repo}, {source.licence}",
        "url": f"https://github.com/{source.repo}/blob/HEAD/{source.path}{anchor}",
    }


def _answer(markdown: str) -> str:
    """The answer as published, without the page furniture, cut at a paragraph to fit."""
    kept: list[str] = []
    fence: str | None = None
    for line in markdown.splitlines():
        if _FENCE.match(line):
            if fence is None:
                fence = line.strip()
            else:
                if "mermaid" not in fence:
                    kept.append(line)
                fence = None
                continue
        if fence is not None:
            if "mermaid" not in fence:
                kept.append(line)
            continue
        if re.search(r"back to top|worth sketching", line, re.IGNORECASE) or line.strip() == "---":
            continue
        line = re.sub(r"<summary>.*?</summary>|!\[[^\]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\*{4,}", "**", _TAG.sub("", line))
        # A link inside the repository goes nowhere from here.
        line = re.sub(r"\[([^\]]+)\]\((?!https?://)[^)]*\)", r"\1", line)
        kept.append(line.rstrip())
    text = textwrap.dedent("\n".join(kept)).strip()

    parts: list[str] = []
    room = ANSWER_CHARS
    for part in _blocks(text):
        room -= len(part) + 2
        if room < 0:
            break
        parts.append(part)
    # A heading or a "such as:" with nothing left under it.
    while parts and re.search(r"^#.*$|^\*\*[^*]+\*\*$|:\**$", parts[-1]):
        parts.pop()
    answer = "\n\n".join(parts)
    return answer if len(answer) >= 40 else ""


def _blocks(text: str) -> list[str]:
    """Paragraphs, with a code block kept whole."""
    blocks: list[list[str]] = [[]]
    fenced = False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        if line.strip() or fenced:
            blocks[-1].append(line)
        elif blocks[-1]:
            blocks.append([])
    return ["\n".join(block) for block in blocks if block]


def _plain(markdown: str) -> str:
    return " ".join(re.sub(r"[`*]|[^\w\s]*[👶⭐🚀][^\w\s]*", "", _TAG.sub("", markdown)).split())


def _anchor(heading: str) -> str:
    """GitHub's own link to a heading."""
    return re.sub(r"[^\w\- ]", "", _plain(heading).lower()).replace(" ", "-")


def _names(topic: str, question: str) -> bool:
    # Short names are also words: "REST" is not "rest", and "Go deeper" is not Go.
    if len(topic) <= 4:
        start = "" if topic.isupper() else r"(?<!^)"
        return bool(re.search(rf"(?<!\w){start}{re.escape(topic)}(?!\w)", question))
    return bool(occurrences(topic, flatten(question)))


def _same_company(company: str, other: str) -> bool:
    if slug(company) == slug(other):
        return True
    mine, theirs = (set(slug(name).split("-")) - COMMON_WORDS for name in (company, other))
    return bool(mine) and mine == theirs


def _open(row: dict[str, Any], formats: set[str]) -> bool:
    """Only pages anyone can read; the rest of the site is paid."""
    return row["format"] in formats and row["access_tier"] == "free"


def _latest(rows: list[dict[str, Any]], formats: set[str]) -> list[dict[str, str]]:
    chosen = [row for row in rows if _open(row, formats)]
    chosen.sort(key=lambda row: row.get("reported") or "", reverse=True)
    return [_reported(row) for row in chosen[:PER_COMPANY]]


def _reported(row: dict[str, Any]) -> dict[str, str]:
    level = f", {row['difficulty']}" if row.get("difficulty") else ""
    rounds = ", ".join(ROUNDS[each] for each in row.get("rounds") or [] if each in ROUNDS)
    when = f" Last reported in {row['reported'][:7]}." if row.get("reported") else ""
    return {
        "question": row["title"],
        # The list keeps one date and one set of rounds per question, not per company.
        "answer": f"{FORMATS[row['format']]}{level}."
        f"{f' Asked in: {rounds} (at any company).' if rounds else ''}{when}"
        " Open the link for the full problem.",
        "example": "",
        "source": REPORTED_CREDIT,
        "url": row["url"],
    }


if __name__ == "__main__":
    # `python -m agents.question_bank "Cisco" "React" "RAG"` prints what is found for each.
    import sys

    async def main(company: str, *topics: str) -> None:
        bank = await load_bank()
        for topic in topics:
            print(f"\n{topic}")
            for item in bank.on_topic(topic, set()):
                print(f"  {item['question']}\n    {item['url']}")
        for stage in ("technical", "design"):
            for group in bank.reported_at(company, stage):
                print(f"\n{group['topic']}")
                for item in group["questions"]:
                    print(f"  {item['question']}: {item['answer']}")

    asyncio.run(main(*sys.argv[1:]))
