"""The job search agent: it widens a search that found too little, and always stops."""

from __future__ import annotations

from typing import Any

import pytest

from agents import discovery
from agents.discovery import MAX_SEARCHES, NextSearch, Search
from config.llm import GenerationError
from sources.base import Filters

TARGETS = Filters(titles=["Node.js"], locations=["India"], workdayMaxPages=1)
PROFILE = {"role": "Engineer", "work": [], "skill": [{"name": "Web", "items": ["MongoDB"]}]}
SOURCES = [{"id": "s1", "name": "Acme"}]


def move(titles: list[str], skills: list[str] | None = None, action: str = "search") -> NextSearch:
    return NextSearch(action=action, titles=titles, skills=skills or [], reason="because")


class World:
    """The scrape and the model, scripted: `found` new jobs per search, `moves` in order."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, found: list[Any], moves: list[Any]) -> None:
        self.found, self.moves = list(found), list(moves)
        self.runs: list[tuple[Filters, int, bool]] = []
        self.prompts: list[str] = []
        monkeypatch.setattr(discovery.scrape, "run_all", self.run_all)
        monkeypatch.setattr(discovery, "generate", self.generate)
        monkeypatch.setattr(discovery, "client", self)

    async def get_profile(self) -> dict[str, Any]:
        return PROFILE

    async def run_all(self, sources, filters, on_result=None, limit=None, expire=True):
        self.runs.append((filters, limit, expire))
        found = self.found.pop(0)
        if isinstance(found, str):
            result = {"error": found}
        else:
            result = {"fetched": 20, "matched": found, "new": found}
            result["otherTitles"] = ["Full Stack Developer"]
        on_result("Acme", result)
        return [("Acme", result)]

    async def generate(self, shape: type, prompt: str, **_: Any) -> NextSearch:
        self.prompts.append(prompt)
        following = self.moves.pop(0)
        if isinstance(following, Exception):
            raise following
        return following


async def run(goal: int = 5) -> tuple[str, list[Search]]:
    searches: list[Search] = []
    reason = await discovery.search_until(goal, SOURCES, TARGETS, lambda *_: None, searches.append)
    return reason, searches


async def test_a_poor_search_is_followed_by_what_the_companies_call_the_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = World(monkeypatch, [0, 5], [move(["Full Stack"], ["mongodb", "Kubernetes"])])

    reason, searches = await run()

    assert "Full Stack Developer" in world.prompts[0]
    assert [s.titles for s in searches] == [["Node.js"], ["Full Stack"]]
    # A skill the user does not have is not searched for.
    assert searches[1].skills == ["MongoDB"]
    # The user's locations are never the model's to change, and one sweep is enough.
    assert world.runs[1][0].locations == ["India"]
    assert [expire for *_, expire in world.runs] == [True, False]
    assert "5 new jobs" in reason


async def test_a_goal_met_by_the_first_search_asks_no_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = World(monkeypatch, [5], [])
    await run()
    assert world.prompts == []


async def test_the_goal_left_is_the_next_searchs_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World(monkeypatch, [2, 3], [move(["Full Stack"])])
    await run()
    assert [limit for _, limit, _ in world.runs] == [5, 3]


async def test_it_stops_at_the_most_searches_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    World(monkeypatch, [0] * 9, [move([f"Title {n}"]) for n in range(9)])
    reason, searches = await run()
    assert len(searches) == MAX_SEARCHES and str(MAX_SEARCHES) in reason


@pytest.mark.parametrize(
    "following",
    [
        move(["node.js"]),
        move(["Senior Engineer", "Manager"]),
        move([], ["Kubernetes"]),
        move([], action="finish"),
        GenerationError("no answer"),
    ],
    ids=["repeat", "generic", "not-a-skill-of-yours", "finish", "model-down"],
)
async def test_nothing_worth_searching_ends_the_run(
    monkeypatch: pytest.MonkeyPatch, following: Any
) -> None:
    World(monkeypatch, [1, 1], [following])
    reason, searches = await run()
    assert len(searches) == 1 and reason


async def test_no_company_answering_ends_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World(monkeypatch, ["ConnectError"], [])
    reason, _ = await run()
    assert "answered" in reason and world.prompts == []
