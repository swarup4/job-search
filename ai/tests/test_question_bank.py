"""Published interview questions: read from their lists, matched to a topic or a company."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Self

import httpx
import pytest

from agents import question_bank
from agents.question_bank import (
    ANSWER_CHARS,
    PRIMER,
    PRIMER_SOURCE,
    Bank,
    Source,
    load_bank,
    questions_in,
)

LISTED = Source("acme/list", "README.md", "MIT", "react|rest-api|agent")
LONG = "This answer is long enough to be worth keeping on the page."


@pytest.mark.parametrize(
    ("markdown", "question", "anchor"),
    [
        (f"5.  ### What is `JSX`?\n\n    {LONG}\n\n    **[⬆ Back to Top](#t)**", "What is JSX?", "#what-is-jsx"),
        (f"### 7. What is MCP?\n<details><summary><b>Answer</b></summary>\n\n{LONG}\n\n</details>", "What is MCP?", "#7-what-is-mcp"),
        (f"## Q. What is a tuple?\n\n{LONG}\n\n## Other\n\nNot this.", "What is a tuple?", "#what-is-a-tuple"),
        (f"**What is regression? ⭐️**\n\n{LONG}\n\n<br/>", "What is regression?", ""),
    ],
)  # fmt: skip
def test_each_list_format_gives_the_question_and_its_answer(
    markdown: str, question: str, anchor: str
) -> None:
    (item,) = questions_in(markdown, LISTED)
    assert (item["question"], item["answer"]) == (question, LONG)
    assert item["url"] == f"https://github.com/acme/list/blob/HEAD/README.md{anchor}"
    assert item["source"] == "acme/list, MIT"


def test_a_long_answer_is_cut_between_paragraphs_and_keeps_its_code_whole() -> None:
    code = "```py\n# 1. not a question\n\nx = 1\n```"
    diagram = "```mermaid\nflowchart LR\n```"
    text = f"### 1. Why?\n{LONG}\n\n{diagram}\n\n{code}\n\n**Next**\n\n{'word ' * ANSWER_CHARS}"
    (item,) = questions_in(text, LISTED)
    assert item["answer"] == f"{LONG}\n\n{code}"


def bank_of(*questions: str) -> Bank:
    items = [
        {"question": q, "answer": LONG, "example": "", "source": "s", "url": "u"} for q in questions
    ]
    return Bank(topics=[(LISTED, items)])


def test_a_topic_takes_the_questions_naming_it_and_too_few_is_none() -> None:
    listed = bank_of("Go deeper on caching", "What is LangGraph?", "Why LangGraph?", "When LangGraph?", "Is Go fast?")  # fmt: skip
    asked = [item["question"] for item in listed.on_topic("LangGraph", set())]
    assert asked == ["What is LangGraph?", "Why LangGraph?", "When LangGraph?"]
    # A question is not shown twice in one round, and "Go deeper" is not about Go.
    assert listed.on_topic("LangGraph", {"Why LangGraph?"}) == []
    assert listed.on_topic("Go", set()) == []


@pytest.mark.parametrize(
    ("topic", "covered"),
    [("React.js", True), ("REST APIs", True), ("AI Agents", True), ("Reactive systems", False), ("Python", False)],
)  # fmt: skip
def test_a_list_covers_only_the_topics_it_names(topic: str, covered: bool) -> None:
    listed = bank_of(*(f"Question {n}?" for n in range(30)))
    assert len(listed.on_topic(topic, set())) == (question_bank.PER_TOPIC if covered else 0)


def test_the_primer_answers_from_its_own_sections() -> None:
    text = f"## CAP theorem\n\n{LONG}\n\n### Trade\n\n{LONG}\n\n### Source(s) and further reading\n\nx\n\n## Next\n"
    (item,) = Bank(primer=text).on_topic("Scaling and reliability", set())
    assert item["question"] == PRIMER["Scaling and reliability"]["CAP theorem"]
    assert item["answer"] == f"{LONG}\n\n**Trade**\n\n{LONG}"
    assert PRIMER_SOURCE.repo in item["url"]


def row(title: str, companies: list[str], **over: Any) -> dict[str, Any]:
    return {
        "title": title, "companies": companies, "format": "algorithm", "difficulty": "easy",
        "access_tier": "free", "rounds": ["oa"], "reported": "2026-10-01", "url": "https://x.test/q",
        **over,
    }  # fmt: skip


def test_a_company_gets_its_own_reported_questions_newest_first() -> None:
    bank = Bank(
        reported=[
            row("Old", ["Expedia"], reported="2025-01"),
            row("New", ["Expedia", "Meta"]),
            row("Paid", ["Expedia"], access_tier="insider"),
            row("Pitch", ["Expedia"], format="product-case"),
            row("Notify", ["Expedia"], format="system-design"),
            row("Other", ["Meta"]),
        ]
    )
    (coding,) = bank.reported_at("Expedia Group", "technical")
    assert [item["question"] for item in coding["questions"]] == ["New", "Old"]
    assert coding["topic"] == "Coding questions reported at Expedia Group"
    (design,) = bank.reported_at("Expedia Group", "design")
    assert [item["question"] for item in design["questions"]] == ["Notify"]

    # A company nobody reported is told so, and gets the most widely reported ones.
    (common,) = bank.reported_at("Kyndryl", "technical")
    assert "none reported" in common["topic"] and common["questions"][0]["question"] == "New"
    assert bank.reported_at("Kyndryl", "design") == []


async def test_lists_are_downloaded_once_and_a_failure_uses_the_old_copy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(question_bank, "QUESTION_BANK_DIR", tmp_path / "bank")
    asked: list[str] = []
    up = True

    class Http:
        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *_: object) -> None: ...

        async def get_text(self, url: str) -> str:
            asked.append(url)
            if not up:
                raise httpx.ConnectError("offline")
            return "" if url.endswith("jsonl") else f"1. ### What is it?\n{LONG}"

    monkeypatch.setattr(question_bank, "Fetcher", Http)
    first = await load_bank()
    downloads = len(asked)
    assert downloads == len(question_bank.SOURCES) + 2
    assert all(url.startswith("https://raw.githubusercontent.com/") for url in asked)
    await load_bank()
    assert len(asked) == downloads

    for kept in (tmp_path / "bank").iterdir():
        os.utime(kept, (0, 0))
    up = False
    assert (await load_bank()).topics == first.topics
    assert len(asked) == downloads * 2

    monkeypatch.setattr(question_bank, "QUESTION_BANK_DIR", tmp_path / "none")
    assert await load_bank() == Bank()


def test_a_page_gives_only_the_questions_it_answers() -> None:
    page = f"""# Top Docker questions?
- [1. What is an image?](#1)

## 1. What is an image?
{LONG}

### Layers
More on layers.

## Book a course
Buy now.

### Why do interviewers ask about Docker?
{LONG}

**Question #2: Why use volumes?**
{LONG}

### What is left empty?
"""
    found = question_bank.questions_on_page(page, "https://www.x.test/docker")
    assert [item["question"] for item in found] == ["What is an image?", "Why use volumes?"]
    assert "More on layers." in found[0]["answer"] and "Buy now" not in found[0]["answer"]
    assert (found[0]["source"], found[0]["url"]) == (
        "x.test, found by web search",
        "https://www.x.test/docker",
    )


async def test_a_web_search_sends_the_skill_alone_once_and_a_failure_is_no_questions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(question_bank, "QUESTION_BANK_DIR", tmp_path)
    sent: list[httpx.Request] = []
    status = 200

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        page = "\n".join(f"## Question number {n}?\n{LONG}" for n in range(9))
        results = [{"url": f"https://{site}.test/q", "raw_content": page} for site in "ab"]
        return httpx.Response(status, json={"results": [*results, {"url": "javascript:x"}]})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        question_bank.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(answer), **kw),
    )
    monkeypatch.setattr(question_bank, "TAVILY_API_KEY", "")
    assert await question_bank.search_web("FastAPI") == [] and sent == []

    monkeypatch.setattr(question_bank, "TAVILY_API_KEY", "k")
    found = await question_bank.search_web("FastAPI")
    assert len(found) == question_bank.PER_TOPIC
    assert await question_bank.search_web("FastAPI") == found and len(sent) == 1
    assert json.loads(sent[0].content)["query"] == "FastAPI interview questions and answers"

    status = 432
    assert await question_bank.search_web("Docker") == []
    assert not (tmp_path / "web__docker.json").exists()


GLASSDOOR_PAGE = """# Cisco interview questions

### [Network Engineer Interview](/Interview/a.htm)

Mar 2, 2025

Interview

Easy.

Interview questions [2]

Question 1

Tell us about OSPF
and its area types read more

[Answer question](/Interview/q.htm)

Question 2

Why?

[### Software Engineer Interview](/Interview/b.htm)

Dec 3, 2025

Interview questions [1]

Question 1

Reverse a linked list

[1 Answer](/Interview/q.htm)
"""


async def test_glassdoor_gives_the_companys_reports_newest_first(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(question_bank, "QUESTION_BANK_DIR", tmp_path)
    monkeypatch.setattr(question_bank, "TAVILY_API_KEY", "k")
    sent: list[dict[str, Any]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        base = "https://www.glassdoor.com/Interview"
        results = [
            {
                "url": f"{base}/Cisco-Systems-Interview-Questions-E1.htm",
                "raw_content": GLASSDOOR_PAGE,
            },
            {"url": f"{base}/Sysco-Interview-Questions-E2.htm", "raw_content": GLASSDOOR_PAGE},
        ]
        return httpx.Response(200, json={"results": results})

    real = httpx.AsyncClient
    monkeypatch.setattr(
        question_bank.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(answer), **kw),
    )
    found = await question_bank.search_glassdoor("Cisco Systems")
    assert [item["question"] for item in found] == [
        "Reverse a linked list",
        "Tell us about OSPF and its area types",
    ]
    assert "Network Engineer, Mar 2025" in found[1]["answer"]
    assert all("Cisco" in item["url"] for item in found)
    assert sent[0]["query"] == "Cisco Systems software engineer interview questions"
    assert await question_bank.search_glassdoor("") == [] and len(sent) == 1
