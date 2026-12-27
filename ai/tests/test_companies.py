"""Testing a board: it reads through the real adapter, and writes nothing anywhere."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from api.companies import service
from api.companies.router import Board
from config.errors import Invalid
from sources import run
from sources.base import Filters, Harvest, Posting
from sources.http import RobotsDisallowed


class ReadOnlyClient:
    """Anything but reading the targets fails, since a missing attribute raises."""

    async def get_preferences(self) -> dict[str, Any]:
        return {"roles": ["LLM"], "locations": ["India"], "skills": ["Python"]}


@pytest.fixture(autouse=True)
def client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "client", ReadOnlyClient())
    monkeypatch.setattr(run, "client", ReadOnlyClient())


def adapter(monkeypatch: pytest.MonkeyPatch, answer: Harvest | Exception) -> list[tuple[Any, ...]]:
    calls: list[tuple[Any, ...]] = []

    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Filters, limit: int | None = None
    ) -> Harvest:
        calls.append((source, await is_stored("any"), filters, limit))
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setitem(run.ADAPTERS, "lever", fetch)
    return calls


async def test_shows_a_sample_and_stores_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    posting = Posting(
        refId="1", title="LLM Engineer", company="", location="Pune", listingUrl="u", html=""
    )
    titles = [f"Other {n}" for n in range(9)]
    calls = adapter(
        monkeypatch, Harvest(fetched=40, postings=[posting, posting], otherTitles=titles, failed=1)
    )

    result = await service.test("lever", {"board": "acme"})

    assert result.fetched == 40 and result.failed == 1 and result.error is None
    assert [(m.title, m.location) for m in result.matches] == [("LLM Engineer", "Pune")]
    assert result.otherTitles == titles[:5]
    source, stored, filters, limit = calls[0]
    assert source["config"] == {"board": "acme"}
    # Jobs already stored still show, or a board that works would look empty.
    assert stored is False
    assert filters.titles == ["LLM"] and filters.skills == ["Python"]
    assert (filters.workdayMaxPages, filters.skillMaxPages, limit) == (1, 1, 5)


async def test_a_board_that_fails_says_why(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter(monkeypatch, httpx.ConnectError("no such host\nFor more information check: x"))
    result = await service.test("lever", {"board": "acme"})
    assert result.error == "ConnectError: no such host" and not result.blocked


async def test_a_robots_refusal_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    adapter(monkeypatch, RobotsDisallowed("https://api.lever.co/"))
    result = await service.test("lever", {"board": "acme"})
    assert result.blocked and result.error


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "192.168.1.4", "nas.local"])
async def test_never_fetches_this_machine_or_its_network(host: str) -> None:
    with pytest.raises(Invalid):
        await service.test("oracle", {"host": host, "site": "CX_1"})


async def test_an_unknown_platform_is_refused() -> None:
    with pytest.raises(Invalid):
        await service.test("taleo", {"board": "acme"})


@pytest.mark.parametrize("value", ["", "a/b", "a?b", "a@b", "a b", "acme\n"])
def test_settings_that_would_change_the_url_are_refused(value: str) -> None:
    with pytest.raises(ValidationError):
        Board(platform="lever", config={"board": value})
