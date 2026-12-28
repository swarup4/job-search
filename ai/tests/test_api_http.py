"""The whole HTTP surface through the app: the bearer check every route shares, the
event streams of all four runs, and the interview endpoint's answers and refusals.

Each run's own logic is tested in its test_api_<name>.py; this file holds what is the
same across them, so a route that drifts from the others shows up here."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from fakeredis import FakeAsyncRedis
from httpx import ASGITransport, AsyncClient

import worker
from agents import analysis, matching
from agents.analysis import AnalysisOutcome, StepResult
from agents.interview import NotScored
from api import deps, runs
from api import events as event_log
from api.analysis import service as analysis_api
from api.discovery import service as discovery_api
from api.enrichment import service as enrichment_api
from api.interview import service as interview_api
from api.scoring import service as scoring_api
from config import broker
from config.llm import BudgetExceeded, GenerationError
from main import create_app
from mcp_servers.jobpilot_api.client import JobPilotApiError

AUTH = {"Authorization": "Bearer good"}
OTHER = {"Authorization": "Bearer other"}

SERVICES = {
    "discovery": discovery_api,
    "analysis": analysis_api,
    "enrichment": enrichment_api,
    "scoring": scoring_api,
}

# What each run is started with, and the events its stubbed work emits, in order.
RUNS: dict[str, tuple[dict[str, Any] | None, list[str]]] = {
    "discovery": (None, ["run_started", "company_done", "run_done"]),
    "analysis": ({"jobIds": ["j1"]}, ["run_started", "step_started", "job_done", "run_done"]),
    # One listing finds both jobs; the second finds none left.
    "enrichment": (
        None,
        ["run_started", "progress", "job_done", "job_done", "progress", "run_done"],
    ),
    "scoring": (
        None,
        ["run_started", "job_started", "job_done", "job_started", "job_done", "run_done"],
    ),
}

AUTHED_ROUTES: list[tuple[str, str, dict[str, Any] | None]] = [
    ("POST", "/api/interview/j1?round=technical", None),
    ("POST", "/api/companies/detect", {"url": "https://jobs.lever.co/acme"}),
    ("POST", "/api/companies/test", {"platform": "lever", "config": {"board": "acme"}}),
    ("POST", "/api/runs/analysis/start", {"jobIds": ["j1"]}),
    ("GET", "/api/runs/analysis/events", None),
    ("POST", "/api/runs/discovery/start", None),
    ("GET", "/api/runs/discovery/events", None),
    ("POST", "/api/runs/enrichment/start", None),
    ("POST", "/api/runs/enrichment/stop", None),
    ("GET", "/api/runs/enrichment/events", None),
    ("POST", "/api/runs/followup/start", None),
    ("GET", "/api/runs/followup/events", None),
    ("POST", "/api/runs/scoring/start", None),
    ("GET", "/api/runs/scoring/events", None),
]
ROUTE_IDS = [f"{method} {path}" for method, path, _ in AUTHED_ROUTES]


class FakeClient:
    """The API server as every run sees it: two accounts, and two jobs to work on."""

    def __init__(self) -> None:
        self.token: str | None = None
        self.accounts = {"good": "u1", "other": "u2"}
        self.account_checks = 0
        self.account_error: Exception | None = None
        self.listing_error: Exception | None = None
        self.unread = ["j1", "j2"]
        self.unscored = ["j1", "j2"]

    def set_token(self, token: str) -> None:
        self.token = token

    async def use_run_token(self) -> None:
        self.token = f"run:{self.token}"

    async def get_account(self) -> dict[str, Any]:
        self.account_checks += 1
        if self.account_error is not None:
            raise self.account_error
        if self.token not in self.accounts:
            raise JobPilotApiError(401, "token is invalid or has been revoked")
        return {"id": self.accounts[self.token]}

    async def list_career_sources(self, enabled: bool | None = None) -> list[dict[str, Any]]:
        if self.listing_error is not None:
            raise self.listing_error
        return [{"id": "s1", "name": "Acme", "platform": "workday", "config": {}}]

    async def get_preferences(self) -> dict[str, Any]:
        return {"roles": ["LLM"], "locations": ["India"]}

    async def unenriched_jobs(self, limit: int) -> dict[str, Any]:
        jobs = [{"id": job_id, "title": f"Job {job_id}"} for job_id in self.unread[:limit]]
        return {"total": len(self.unread), "jobs": jobs}

    async def list_unscored_jobs(self, limit: int, relevant: bool = False) -> list[dict[str, Any]]:
        if self.listing_error is not None:
            raise self.listing_error
        return (await self.unscored_jobs(limit, relevant))["jobs"]

    async def unscored_jobs(self, limit: int, relevant: bool = False) -> dict[str, Any]:
        jobs = [{"id": job_id, "title": f"Job {job_id}"} for job_id in self.unscored[:limit]]
        return {"total": len(self.unscored), "jobs": jobs}


async def logged(name: str) -> list[dict[str, Any]]:
    """The run's events as its worker wrote them to Redis."""
    store = SERVICES[name].store
    found = await store.current()
    assert found is not None
    key = store.key(found[0].id, "events")
    return [json.loads(event) for event in await broker.redis.lrange(key, 0, -1)]


@pytest.fixture
def gate() -> asyncio.Event:
    """Open by default; a test clears it to hold every run's work until it is set."""
    event = asyncio.Event()
    event.set()
    return event


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, gate: asyncio.Event) -> FakeClient:
    client = FakeClient()
    monkeypatch.setattr(deps, "client", client)
    monkeypatch.setattr(deps, "_verified", {})
    for service in SERVICES.values():
        monkeypatch.setattr(service, "client", client)

    async def run_all(
        sources: list[dict[str, Any]],
        filters: Any = None,
        on_result: Callable[[str, dict[str, Any]], None] | None = None,
        limit: int | None = None,
    ) -> None:
        await gate.wait()
        for source in sources:
            assert on_result is not None
            on_result(source["name"], {"fetched": 4, "matched": 1, "new": 1})

    async def analyze_many(
        take: Callable[[], Awaitable[str | None]],
        on_result: Callable[[AnalysisOutcome], None] | None = None,
        at_once: int = 2,
        on_event: Callable[[dict[str, Any]], None] | None = None,
        run_id: str | None = None,
    ) -> None:
        await gate.wait()
        assert on_result is not None and on_event is not None
        while (job_id := await take()) is not None:
            on_event({"type": "step_started", "jobId": job_id, "step": "details"})
            on_result(AnalysisOutcome(jobId=job_id, score=50))

    async def enrich(
        job_id: str, on_event: Any = None, run_id: str | None = None
    ) -> AnalysisOutcome:
        await gate.wait()
        client.unread.remove(job_id)
        return AnalysisOutcome(jobId=job_id, steps={"techStack": StepResult(ok=True, note="")})

    async def score_job(job_id: str, run_id: str | None = None) -> dict[str, Any]:
        await gate.wait()
        client.unscored.remove(job_id)
        return {"jobId": job_id, "score": 70}

    monkeypatch.setattr(discovery_api.scrape, "run_all", run_all)
    monkeypatch.setattr(analysis, "analyze_many", analyze_many)
    monkeypatch.setattr(analysis, "enrich", enrich)
    monkeypatch.setattr(matching, "rectify", score_job)
    return client


@pytest.fixture
async def api(fake: FakeClient) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def finish(name: str) -> None:
    task = SERVICES[name].process.inline
    assert task is not None
    await task


async def start(api: AsyncClient, name: str, headers: dict[str, str] = AUTH) -> httpx.Response:
    body, _ = RUNS[name]
    return await api.post(f"/api/runs/{name}/start", json=body, headers=headers)


def parse_stream(body: str) -> list[tuple[str, str, dict[str, Any]]]:
    """(id, event, data) for each server-sent event, keep-alive comments skipped."""
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if not line.startswith(":")
        )
        if fields:
            events.append((fields["id"], fields["event"], json.loads(fields["data"])))
    return events


async def call(
    api: AsyncClient,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    return await api.request(method, path, json=body, headers=headers or {})


# --- /health ---------------------------------------------------------------------


async def test_health_answers_without_a_token(api: AsyncClient, fake: FakeClient) -> None:
    response = await api.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert fake.account_checks == 0


# --- the bearer check every route shares -----------------------------------------


@pytest.mark.parametrize(("method", "path", "body"), AUTHED_ROUTES, ids=ROUTE_IDS)
async def test_every_route_refuses_a_call_without_a_token(
    api: AsyncClient, fake: FakeClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = await call(api, method, path, body)

    assert response.status_code == 401
    assert response.json() == {"detail": "missing bearer token"}
    # Refused before the server is asked anything.
    assert fake.account_checks == 0


@pytest.mark.parametrize(("method", "path", "body"), AUTHED_ROUTES, ids=ROUTE_IDS)
async def test_every_route_refuses_a_token_the_server_rejects(
    api: AsyncClient, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = await call(api, method, path, body, {"Authorization": "Bearer forged"})

    assert response.status_code == 401
    assert response.json()["detail"] == "token is invalid or has been revoked"


@pytest.mark.parametrize(
    "authorization", ["Basic Z29vZDp4", "Bearer", "Bearer ", "good", "Token good"]
)
async def test_only_a_bearer_scheme_with_a_token_is_accepted(
    api: AsyncClient, fake: FakeClient, authorization: str
) -> None:
    response = await api.get("/api/runs/scoring/events", headers={"Authorization": authorization})

    assert response.status_code == 401
    assert fake.account_checks == 0


async def test_the_scheme_is_matched_without_regard_to_case(api: AsyncClient) -> None:
    response = await api.get("/api/runs/scoring/events", headers={"Authorization": "bearer good"})
    assert response.status_code == 204


async def test_a_server_failure_checking_the_token_is_a_bad_gateway(
    api: AsyncClient, fake: FakeClient
) -> None:
    fake.account_error = JobPilotApiError(500, "database is down")

    response = await api.get("/api/runs/scoring/events", headers=AUTH)

    assert response.status_code == 502
    assert response.json()["detail"] == "database is down"


async def test_an_unreachable_server_is_a_bad_gateway(api: AsyncClient, fake: FakeClient) -> None:
    fake.account_error = httpx.ConnectError("connection refused")

    response = await api.get("/api/runs/scoring/events", headers=AUTH)

    assert response.status_code == 502
    assert response.json()["detail"] == "cannot reach the JobPilot API"


async def test_a_failed_check_is_not_cached(api: AsyncClient, fake: FakeClient) -> None:
    fake.account_error = httpx.ConnectError("connection refused")
    assert (await api.get("/api/runs/scoring/events", headers=AUTH)).status_code == 502

    fake.account_error = None
    assert (await api.get("/api/runs/scoring/events", headers=AUTH)).status_code == 204
    assert fake.account_checks == 2


async def test_one_check_serves_every_route_for_the_same_token(
    api: AsyncClient, fake: FakeClient
) -> None:
    for name in RUNS:
        assert (await api.get(f"/api/runs/{name}/events", headers=AUTH)).status_code == 204
    assert fake.account_checks == 1


# --- the event streams -------------------------------------------------------------


@pytest.mark.parametrize("name", RUNS)
async def test_no_run_yet_is_an_empty_answer(api: AsyncClient, name: str) -> None:
    response = await api.get(f"/api/runs/{name}/events", headers=AUTH)

    assert response.status_code == 204
    assert response.content == b""


@pytest.mark.parametrize("name", RUNS)
async def test_a_finished_run_streams_every_event_in_order(api: AsyncClient, name: str) -> None:
    started = await start(api, name)
    assert started.status_code == 202, started.text
    await finish(name)

    response = await api.get(f"/api/runs/{name}/events", headers=AUTH)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    events = parse_stream(response.text)
    assert [kind for _, kind, _ in events] == RUNS[name][1]
    assert [event_id for event_id, _, _ in events] == [str(n) for n in range(len(events))]
    # The SSE event name and the payload's type are the same thing, said twice.
    assert all(kind == data["type"] for _, kind, data in events)
    assert all(data["replay"] for _, _, data in events)
    assert events[0][2]["run"]["id"] == started.json()["id"]
    assert events[-1][2]["status"] == "done"


@pytest.mark.parametrize("name", RUNS)
async def test_a_page_following_a_live_run_hears_each_event_as_new(
    api: AsyncClient, gate: asyncio.Event, name: str
) -> None:
    gate.clear()
    await start(api, name)
    # Let the run reach its held work: enrichment lists and scoring announces a job first.
    await asyncio.sleep(0.05)
    before = len(await logged(name))
    following = asyncio.create_task(api.get(f"/api/runs/{name}/events", headers=AUTH))
    # Let the stream connect and replay what is already there before the work is let go.
    await asyncio.sleep(0.05)
    gate.set()
    await finish(name)

    events = parse_stream((await following).text)

    # The log, not RUNS: held together, enrichment's two jobs interleave with its listing.
    assert [kind for _, kind, _ in events] == [e["type"] for e in await logged(name)]
    assert [data["replay"] for _, _, data in events] == [
        index < before for index in range(len(events))
    ]
    assert before < len(events)


@pytest.mark.parametrize("name", RUNS)
async def test_a_reconnect_resumes_after_the_last_event_seen(api: AsyncClient, name: str) -> None:
    await start(api, name)
    await finish(name)

    response = await api.get(f"/api/runs/{name}/events", headers={**AUTH, "Last-Event-ID": "0"})

    events = parse_stream(response.text)
    assert [kind for _, kind, _ in events] == RUNS[name][1][1:]
    assert events[0][0] == "1"


async def test_a_last_event_id_that_is_not_a_number_replays_everything(
    api: AsyncClient,
) -> None:
    await start(api, "scoring")
    await finish("scoring")

    response = await api.get("/api/runs/scoring/events", headers={**AUTH, "Last-Event-ID": "abc"})

    assert [kind for _, kind, _ in parse_stream(response.text)] == RUNS["scoring"][1]


@pytest.mark.parametrize("name", RUNS)
async def test_another_account_cannot_follow_your_run(api: AsyncClient, name: str) -> None:
    await start(api, name)
    await finish(name)

    assert (await api.get(f"/api/runs/{name}/events", headers=OTHER)).status_code == 204


async def test_a_quiet_stream_leaves_redis_alone(
    api: AsyncClient, gate: asyncio.Event, redis: FakeAsyncRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    reads: list[str] = []
    lrange = redis.lrange

    async def counted(key: str, *span: int) -> list[str]:
        reads.append(key)
        return await lrange(key, *span)

    gate.clear()
    await start(api, "scoring")
    following = asyncio.create_task(api.get("/api/runs/scoring/events", headers=AUTH))
    await asyncio.sleep(0.05)
    monkeypatch.setattr(redis, "lrange", counted)
    await asyncio.sleep(0.7)
    quiet = len(reads)
    gate.set()
    await finish("scoring")

    assert quiet == 0
    assert [kind for _, kind, _ in parse_stream((await following).text)] == RUNS["scoring"][1]


async def test_a_stream_ends_when_a_newer_run_replaces_its_own(
    api: AsyncClient, gate: asyncio.Event, redis: FakeAsyncRedis
) -> None:
    gate.clear()
    await start(api, "scoring")
    following = asyncio.create_task(api.get("/api/runs/scoring/events", headers=AUTH))
    await asyncio.sleep(0.05)
    current = await scoring_api.store.current()
    assert current is not None
    await scoring_api.store.begin(current[0].model_copy(update={"id": "newer"}), "u1")

    body = (await asyncio.wait_for(following, 2)).text
    gate.set()
    await finish("scoring")

    assert "run_done" not in body


async def test_an_idle_stream_is_kept_alive(
    api: AsyncClient, gate: asyncio.Event, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(event_log, "KEEPALIVE_SECONDS", 0.005)
    gate.clear()
    await start(api, "scoring")
    following = asyncio.create_task(api.get("/api/runs/scoring/events", headers=AUTH))
    await asyncio.sleep(0.05)
    gate.set()
    await finish("scoring")

    body = (await following).text

    assert ": keepalive\n\n" in body
    # A comment line is not an event: the run's events are still all there, in order.
    assert [kind for _, kind, _ in parse_stream(body)] == RUNS["scoring"][1]


@pytest.mark.parametrize("name", RUNS)
async def test_a_run_no_worker_picks_up_is_failed_and_the_next_start_runs(
    api: AsyncClient, name: str, monkeypatch: pytest.MonkeyPatch, redis: FakeAsyncRedis
) -> None:
    """With no worker running, a run would say "running" forever and refuse every click."""

    async def no_worker(*args: Any, **kwargs: Any) -> None:
        return None

    service = SERVICES[name]
    inline = service.process.kiq
    monkeypatch.setattr(service.process, "kiq", no_worker)
    first = (await start(api, name)).json()
    long_ago = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    await redis.hset(service.store.key(first["id"], "run"), "startedAt", json.dumps(long_ago))

    events = parse_stream((await api.get(f"/api/runs/{name}/events", headers=AUTH)).text)

    done = events[-1][2]
    assert (done["type"], done["status"]) == ("run_done", "failed")
    assert "worker" in done["error"]
    async for key in redis.scan_iter(match="jobpilot:*"):
        assert 0 < await redis.ttl(key) <= runs.KEEP_FINISHED_SECONDS, key
    monkeypatch.setattr(service.process, "kiq", inline)
    second = await start(api, name)
    await finish(name)
    assert second.status_code == 202 and second.json()["id"] != first["id"]


async def test_a_page_already_open_hears_that_the_worker_died(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch, redis: FakeAsyncRedis
) -> None:
    async def no_worker(*args: Any, **kwargs: Any) -> None:
        return None

    store = discovery_api.store
    monkeypatch.setattr(event_log, "KEEPALIVE_SECONDS", 0.05)
    monkeypatch.setattr(discovery_api.process, "kiq", no_worker)
    run_id = (await start(api, "discovery")).json()["id"]
    await redis.set(store.key(run_id, "alive"), "1")
    following = asyncio.create_task(api.get("/api/runs/discovery/events", headers=AUTH))
    await asyncio.sleep(0.2)
    assert not following.done()

    long_ago = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    await redis.hset(store.key(run_id, "run"), "startedAt", json.dumps(long_ago))
    await redis.delete(store.key(run_id, "alive"))

    events = parse_stream((await asyncio.wait_for(following, 5)).text)
    assert (events[-1][1], events[-1][2]["status"]) == ("run_done", "failed")


@pytest.mark.parametrize("name", RUNS)
async def test_every_part_of_a_run_expires_by_itself(
    api: AsyncClient,
    name: str,
    gate: asyncio.Event,
    monkeypatch: pytest.MonkeyPatch,
    redis: FakeAsyncRedis,
) -> None:
    """A worker can die at any moment, and then nothing is left running to clean up."""

    async def never_ends(*args: Any) -> None:
        """Only the end of a run calls this on the client itself."""

    monkeypatch.setattr(redis, "expire", never_ends)
    gate.clear()
    await start(api, name)
    await asyncio.sleep(0.05)
    if name == "enrichment":
        await api.post("/api/runs/enrichment/stop", headers=AUTH)
    gate.set()
    await finish(name)

    keys = [key async for key in redis.scan_iter(match="jobpilot:*")]
    parts = {key.rsplit(":", 1)[1] for key in keys}
    assert {"current", "run", "owner", "events"} < parts
    for key in keys:
        assert await redis.ttl(key) > runs.KEEP_FINISHED_SECONDS, key


def test_a_worker_deletes_a_runs_message_when_it_takes_it() -> None:
    """It carries the caller's token, so it must not wait for a run that may never end."""
    assert [task.labels["ack_type"] for task in worker.TASKS] == ["when_received"] * 5


# --- starting and stopping -----------------------------------------------------------


@pytest.mark.parametrize("name", RUNS)
async def test_a_second_start_returns_the_running_one_and_another_account_is_refused(
    api: AsyncClient, gate: asyncio.Event, name: str
) -> None:
    gate.clear()
    first = await start(api, name)
    again = await start(api, name)
    other = await start(api, name, OTHER)
    gate.set()
    await finish(name)

    assert first.status_code == 202
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]
    assert other.status_code == 409
    assert "already in progress" in other.json()["detail"]


@pytest.mark.parametrize("name", RUNS)
async def test_a_finished_run_does_not_block_the_next(api: AsyncClient, name: str) -> None:
    first = await start(api, name)
    await finish(name)
    # The jobs the stubs consumed come back, so the second run has work too.
    SERVICES[name].client.unread = ["j1", "j2"]
    SERVICES[name].client.unscored = ["j1", "j2"]

    second = await start(api, name, OTHER)
    await finish(name)

    assert second.status_code == 202
    assert second.json()["id"] != first.json()["id"]


async def test_stop_answers_the_run_and_the_stream_ends_stopped(
    api: AsyncClient, gate: asyncio.Event
) -> None:
    gate.clear()
    started = (await start(api, "enrichment")).json()
    # Let the run take both jobs, so stop lands while they are in hand.
    await asyncio.sleep(0.01)
    stopped = await api.post("/api/runs/enrichment/stop", headers=AUTH)
    gate.set()
    await finish("enrichment")

    assert stopped.status_code == 200
    assert stopped.json()["id"] == started["id"]
    events = parse_stream((await api.get("/api/runs/enrichment/events", headers=AUTH)).text)
    done = events[-1][2]
    assert (done["type"], done["status"], done["enriched"]) == ("run_done", "stopped", 2)
    assert done["remaining"] == 0


async def test_stop_after_the_run_has_ended_is_refused(api: AsyncClient) -> None:
    await start(api, "enrichment")
    await finish("enrichment")

    response = await api.post("/api/runs/enrichment/stop", headers=AUTH)

    assert response.status_code == 422
    assert response.json() == {"detail": "you have no enrichment run going"}


# --- domain errors on start ------------------------------------------------------------


async def test_bulk_analysis_with_nothing_unscored_is_invalid(
    api: AsyncClient, fake: FakeClient
) -> None:
    fake.unscored = []

    response = await api.post("/api/runs/analysis/start", json={"newest": 5}, headers=AUTH)

    assert response.status_code == 422
    assert response.json() == {"detail": "no new jobs to analyze"}
    assert await analysis_api.store.current() is None


@pytest.mark.parametrize(
    "error",
    [JobPilotApiError(500, "listing broke"), httpx.ConnectError("connection refused")],
    ids=["server-error", "unreachable"],
)
async def test_bulk_analysis_that_cannot_list_jobs_is_a_bad_gateway(
    api: AsyncClient, fake: FakeClient, error: Exception
) -> None:
    fake.listing_error = error

    response = await api.post("/api/runs/analysis/start", json={"newest": 5}, headers=AUTH)

    assert response.status_code == 502
    assert response.json()["detail"].startswith("could not list jobs:")


async def test_a_malformed_start_body_is_refused_before_any_run(api: AsyncClient) -> None:
    response = await api.post("/api/runs/enrichment/start", json={"jobIds": []}, headers=AUTH)

    assert response.status_code == 422
    assert await enrichment_api.store.current() is None


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (JobPilotApiError(503, "registry unavailable"), 502),
        (JobPilotApiError(401, "token expired"), 401),
        (JobPilotApiError(404, "gone"), 404),
        (httpx.ConnectError("refused"), 502),
    ],
)
async def test_discovery_that_cannot_list_its_sources_maps_the_failure(
    fake: FakeClient, error: Exception, expected: int
) -> None:
    fake.listing_error = error
    transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.post("/api/runs/discovery/start", headers=AUTH)

    assert response.status_code == expected
    assert await discovery_api.store.current() is None


# --- POST /api/interview/{job_id} -----------------------------------------------------


def build_with(monkeypatch: pytest.MonkeyPatch, outcome: dict[str, Any] | Exception) -> list[tuple[str, str]]:
    """Replace the agent: answer `outcome`, or raise it when it is an exception."""
    calls: list[tuple[str, str]] = []

    async def build_prep(job_id: str, stage: str) -> dict[str, Any]:
        calls.append((job_id, stage))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(interview_api.interview, "build_prep", build_prep)
    return calls


def usage_recorded(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str | None]]:
    stored: list[tuple[str, str | None]] = []

    async def store_usage(run_kind: str, run_id: str | None, usage: Any) -> None:
        stored.append((run_kind, run_id))

    monkeypatch.setattr(interview_api, "store_usage", store_usage)
    return stored


async def test_an_interview_pack_is_built_and_returned(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = {"questionGroups": [], "stories": [], "gaps": []}
    calls = build_with(monkeypatch, pack)
    stored = usage_recorded(monkeypatch)

    response = await api.post("/api/interview/j1?round=technical", headers=AUTH)

    assert response.status_code == 201
    assert response.json() == pack
    assert calls == [("j1", "technical")]
    assert stored == [("interview", None)]

    for query in ("", "?round=lunch"):
        assert (await api.post(f"/api/interview/j1{query}", headers=AUTH)).status_code == 422
    assert len(calls) == 1


async def test_an_interview_pack_needs_a_token(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = build_with(monkeypatch, {})

    assert (await api.post("/api/interview/j1?round=technical")).status_code == 401
    assert calls == []


@pytest.mark.parametrize(
    ("error", "code", "detail"),
    [
        (NotScored("analyze this job first"), 409, "analyze this job first"),
        (JobPilotApiError(401, "expired"), 401, interview_api.EXPIRED),
        (JobPilotApiError(404, "job not found"), 404, "job not found"),
        (JobPilotApiError(422, "no application"), 422, "no application"),
        (JobPilotApiError(503, "busy"), 502, "busy"),
        (GenerationError("would not produce a valid PrepDraft"), 502, None),
        (BudgetExceeded("prompt is ~12000 tokens; the budget is 9830"), 502, None),
        (httpx.ConnectError("connection refused"), 502, None),
    ],
    ids=[
        "not-scored", "expired", "not-found", "refused", "server-5xx", "invalid-reply",
        "over-budget", "unreachable",
    ],
)  # fmt: skip
async def test_an_interview_refusal_maps_to_its_status(
    api: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    code: int,
    detail: str | None,
) -> None:
    build_with(monkeypatch, error)
    stored = usage_recorded(monkeypatch)

    response = await api.post("/api/interview/j1?round=technical", headers=AUTH)

    assert response.status_code == code
    body = response.json()
    assert isinstance(body["detail"], str)
    if detail is not None:
        assert body["detail"] == detail
    if isinstance(error, GenerationError):
        assert body["detail"] == str(error)
    # A failed build still spent its tokens.
    assert stored == [("interview", None)]


async def test_an_unreachable_model_names_what_failed(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_with(monkeypatch, httpx.ConnectError("connection refused"))
    usage_recorded(monkeypatch)

    response = await api.post("/api/interview/j1?round=technical", headers=AUTH)

    assert response.json()["detail"].startswith("could not reach the model or the API server")


async def test_the_job_id_in_the_path_reaches_the_agent_unchanged(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = build_with(monkeypatch, {"jobId": "x"})
    usage_recorded(monkeypatch)

    await api.post("/api/interview/6650f0c2a1b2c3d4e5f60718?round=design", headers=AUTH)

    assert calls == [("6650f0c2a1b2c3d4e5f60718", "design")]
