"""The scrape run around the adapters: how one company's failure is reported, what a run
reads when it is not told, and the limits it keeps. The write path and the limit's
effect on ingest are in test_sources_ingest.py."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest

from mcp_servers.jobpilot_api.client import JobPilotApiError
from sources import run
from sources.base import Filters, Harvest
from sources.expiry import Sweep
from sources.http import Fetcher

FILTERS = Filters(titles=["LLM"], locations=["India"], workdayMaxPages=1)


def raising(error: Exception) -> run.Adapter:
    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        raise error

    return fetch


class RunClient:
    """The calls `run_all` makes itself, recorded."""

    def __init__(self) -> None:
        self.recorded: list[tuple[str, dict[str, Any]]] = []
        self.source_listings: list[bool | None] = []
        self.preference_reads = 0

    async def description_stored(self, url: str) -> bool:
        return False

    async def record_source_result(self, source_id: str, result: dict[str, Any]) -> None:
        self.recorded.append((source_id, result))

    async def list_career_sources(self, enabled: bool | None = None) -> list[dict[str, Any]]:
        self.source_listings.append(enabled)
        return [{"id": "s1", "name": "Acme", "platform": "workday"}]

    async def get_preferences(self) -> dict[str, Any]:
        self.preference_reads += 1
        return {"roles": ["Platform Engineer"], "locations": ["Pune"]}


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> RunClient:
    fake = RunClient()
    monkeypatch.setattr(run, "client", fake)
    return fake


@pytest.fixture
def sweeps(monkeypatch: pytest.MonkeyPatch) -> list[Fetcher]:
    seen: list[Fetcher] = []

    async def sweep(http: Fetcher) -> Sweep:
        seen.append(http)
        return Sweep(checked=1)

    monkeypatch.setattr(run, "sweep", sweep)
    return seen


# --- one company -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "named"),
    [
        (httpx.ConnectError("connection refused"), "ConnectError: connection refused"),
        (KeyError("tenant"), "KeyError: 'tenant'"),
        (ValueError("not JSON"), "ValueError: not JSON"),
    ],
    ids=["unreachable", "bad-config", "bad-answer"],
)
async def test_a_company_that_fails_is_reported_and_not_raised(
    monkeypatch: pytest.MonkeyPatch, error: Exception, named: str
) -> None:
    monkeypatch.setitem(run.ADAPTERS, "workday", raising(error))

    result = await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]

    assert result == {
        "fetched": 0, "matched": 0, "new": 0, "duplicate": 0, "failed": 0, "error": named,
    }  # fmt: skip


async def test_a_platform_with_no_adapter_is_reported_as_an_error() -> None:
    result = await run.run_source({"platform": "greenhouse"}, None, FILTERS)  # type: ignore[arg-type]

    assert result["error"] == "KeyError: 'greenhouse'"
    assert result["new"] == 0


async def test_a_long_error_is_cut_to_fit_the_report(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(run.ADAPTERS, "workday", raising(ValueError("x" * 1000)))

    result = await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]

    assert len(result["error"]) == 300


@pytest.mark.parametrize("status", [401, 500])
async def test_a_refusal_from_the_api_server_ends_the_run(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    """The adapter's stored-check is a call to the server, so its refusal is the run's."""
    monkeypatch.setitem(run.ADAPTERS, "workday", raising(JobPilotApiError(status, "no")))

    with pytest.raises(JobPilotApiError):
        await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]


async def test_the_adapter_is_handed_the_servers_stored_check(
    monkeypatch: pytest.MonkeyPatch, client: RunClient
) -> None:
    handed: list[Any] = []

    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        handed.append((is_stored, filters))
        return Harvest()

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)
    await run.run_source({"platform": "workday"}, None, FILTERS)  # type: ignore[arg-type]

    assert handed == [(client.description_stored, FILTERS)]


# --- the budget ------------------------------------------------------------------


def test_no_limit_is_never_spent() -> None:
    budget = run.Budget(None)
    for _ in range(1000):
        budget.use()
    assert not budget.spent
    assert budget.left is None


def test_a_limit_is_spent_once_used_up() -> None:
    budget = run.Budget(2)
    assert not budget.spent
    budget.use()
    assert (budget.spent, budget.left) == (False, 1)
    budget.use()
    assert (budget.spent, budget.left) == (True, 0)


def test_a_limit_of_zero_is_spent_from_the_start() -> None:
    assert run.Budget(0).spent


# --- the whole run ---------------------------------------------------------------


async def test_a_run_told_nothing_reads_the_enabled_sources_and_saved_targets(
    monkeypatch: pytest.MonkeyPatch, client: RunClient, sweeps: list[Fetcher]
) -> None:
    given: list[Filters] = []

    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Filters, limit: Any = None
    ) -> Harvest:
        given.append(filters)
        return Harvest(fetched=3)

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)

    results = await run.run_all()

    assert client.source_listings == [True]
    assert client.preference_reads == 1
    assert given[0].titles == ["Platform Engineer"]
    assert [name for name, _ in results] == ["Acme"]
    assert client.recorded == [("s1", results[0][1])]


async def test_sources_and_filters_given_are_used_as_they_are(
    monkeypatch: pytest.MonkeyPatch, client: RunClient, sweeps: list[Fetcher]
) -> None:
    monkeypatch.setitem(run.ADAPTERS, "workday", raising(ValueError("x")))
    sources = [{"id": "s9", "name": "Zoom", "platform": "workday"}]

    await run.run_all(sources, FILTERS)

    assert client.source_listings == []
    assert client.preference_reads == 0


async def test_every_company_is_reported_even_when_one_fails(
    monkeypatch: pytest.MonkeyPatch, client: RunClient, sweeps: list[Fetcher]
) -> None:
    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        if source["name"] == "Broken":
            raise httpx.ReadTimeout("slow")
        return Harvest(fetched=2)

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)
    heard: list[str] = []
    sources = [
        {"id": f"s{n}", "name": name, "platform": "workday"}
        for n, name in enumerate(["Acme", "Broken", "Zoom"])
    ]

    results = dict(await run.run_all(sources, FILTERS, on_result=lambda n, _: heard.append(n)))

    assert sorted(heard) == ["Acme", "Broken", "Zoom"]
    assert results["Broken"]["error"].startswith("ReadTimeout")
    assert results["Acme"]["fetched"] == 2
    # A failed company is still recorded: its last result says it failed.
    assert sorted(source_id for source_id, _ in client.recorded) == ["s0", "s1", "s2"]


async def test_no_more_companies_run_at_once_than_the_cap(
    monkeypatch: pytest.MonkeyPatch, client: RunClient, sweeps: list[Fetcher]
) -> None:
    in_flight, peak = 0, 0

    async def fetch(
        source: Any, http: Any, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.005)
        in_flight -= 1
        return Harvest()

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)
    monkeypatch.setattr(run, "COMPANIES_AT_ONCE", 2)
    sources = [{"id": f"s{n}", "name": f"Co{n}", "platform": "workday"} for n in range(6)]

    await run.run_all(sources, FILTERS)

    assert peak == 2


async def test_the_expiry_sweep_runs_once_on_the_runs_own_fetcher(
    monkeypatch: pytest.MonkeyPatch, client: RunClient, sweeps: list[Fetcher]
) -> None:
    fetchers: list[Fetcher] = []

    async def fetch(
        source: Any, http: Fetcher, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        fetchers.append(http)
        return Harvest()

    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)
    sources = [{"id": f"s{n}", "name": f"Co{n}", "platform": "workday"} for n in range(3)]

    await run.run_all(sources, FILTERS)

    assert len(sweeps) == 1
    assert all(fetcher is sweeps[0] for fetcher in fetchers)


async def test_a_failed_sweep_still_returns_the_runs_results(
    monkeypatch: pytest.MonkeyPatch, client: RunClient
) -> None:
    async def sweep(http: Fetcher) -> Sweep:
        raise JobPilotApiError(500, "server down")

    async def fetch(
        source: Any, http: Fetcher, is_stored: Any, filters: Any, limit: Any = None
    ) -> Harvest:
        return Harvest(fetched=4)

    monkeypatch.setattr(run, "sweep", sweep)
    monkeypatch.setitem(run.ADAPTERS, "workday", fetch)

    results = await run.run_all([{"id": "s1", "name": "Co1", "platform": "workday"}], FILTERS)

    assert [name for name, _ in results] == ["Co1"]


async def test_a_dead_token_ends_the_whole_run(
    monkeypatch: pytest.MonkeyPatch, client: RunClient, sweeps: list[Fetcher]
) -> None:
    monkeypatch.setitem(run.ADAPTERS, "workday", raising(JobPilotApiError(401, "expired")))

    with pytest.raises(JobPilotApiError):
        await run.run_all([{"id": "s1", "name": "Acme", "platform": "workday"}], FILTERS)

    assert client.recorded == []
    assert sweeps == []
