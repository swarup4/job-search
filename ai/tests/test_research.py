"""Company research keeps only sentences its sources really contain."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from agents import research
from agents.research import MAX_STEPS, ResearchMove
from sources import http as source_http

JOB = {"id": "j1", "title": "Engineer", "company": "Zoom"}
FACT = "Zoom Communications makes video conferencing software."
PAGES = {
    "/wiki/Zoom": "<li>Zoom Communications, a company</li>",
    "/wiki/Zoom_Communications": f"<p><b>{FACT}</b><sup>[1]</sup></p>" + "<p>More text.</p>" * 60,
}


def move(action: str, title: str = "", facts: list[str] | None = None) -> ResearchMove:
    return ResearchMove(facts=facts or [], action=action, title=title)


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Wikipedia as a fake transport; every page asked for, in order."""
    paths: list[str] = []

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        paths.append(request.url.path)
        page = PAGES.get(request.url.path)
        return httpx.Response(200, text=page) if page else httpx.Response(404)

    monkeypatch.setattr(
        research, "Fetcher", lambda: source_http.Fetcher(httpx.MockTransport(answer))
    )
    return paths


def scripted(monkeypatch: pytest.MonkeyPatch, *moves: ResearchMove) -> list[str]:
    prompts: list[str] = []
    waiting = list(moves)

    async def generate(shape: type, prompt: str, **_: Any) -> ResearchMove:
        prompts.append(prompt)
        return waiting.pop(0)

    monkeypatch.setattr(research, "generate", generate)
    return prompts


async def test_it_finds_the_right_page_and_drops_an_invented_fact(
    monkeypatch: pytest.MonkeyPatch, asked: list[str]
) -> None:
    prompts = scripted(
        monkeypatch,
        move("read_page", "Zoom Communications"),
        move("finish", facts=[FACT, "Zoom was founded on the Moon in 1802."]),
    )

    found = await research.research_company(JOB)

    assert asked == ["/wiki/Zoom", "/wiki/Zoom_Communications"]
    # A disambiguation page is read by its list.
    assert "Zoom Communications, a company" in prompts[0]
    assert [fact.fact for fact in found.facts] == [FACT]
    assert found.facts[0].url.endswith("/wiki/Zoom_Communications")


async def test_a_page_not_named_for_the_company_is_never_requested(
    monkeypatch: pytest.MonkeyPatch, asked: list[str]
) -> None:
    scripted(monkeypatch, move("read_page", "Secret notes about me"), move("finish"))
    found = await research.research_company(JOB)
    assert asked == ["/wiki/Zoom"]
    assert found.facts == [] and "Zoom" in found.note


async def test_with_no_page_it_reads_the_posting(
    monkeypatch: pytest.MonkeyPatch, asked: list[str]
) -> None:
    class Api:
        async def get_description_for_job(self, job_id: str) -> dict[str, Any]:
            return {"url": "https://jobs.example.com/1", "jdText": "Tinyco builds kettles in Pune."}

    monkeypatch.setattr(research, "jobpilot_api", Api())
    scripted(
        monkeypatch,
        move("read_posting"),
        move("finish", facts=["Tinyco builds kettles in Pune."]),
    )
    found = await research.research_company({**JOB, "company": "Tinyco"})
    assert found.facts[0].source == "The job posting"


async def test_it_always_stops(monkeypatch: pytest.MonkeyPatch, asked: list[str]) -> None:
    scripted(monkeypatch, *(move("read_page", f"Zoom {n}") for n in range(20)))
    await research.research_company(JOB)
    assert len(asked) == MAX_STEPS


@pytest.mark.parametrize(
    ("company", "title", "same"),
    [
        ("Zoom", "Zoom Communications", True),
        ("Tata Consultancy Services", "Tata Group", True),
        ("Acme Technologies", "Rival Technologies", False),
        ("Global Services", "Global Services", True),
    ],
)
def test_which_titles_name_the_company(company: str, title: str, same: bool) -> None:
    assert research._names(company, title) is same
