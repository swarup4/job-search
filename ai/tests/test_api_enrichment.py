"""The Enrich button: every unread posting read into its fields, one at a time."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fakeredis import FakeAsyncRedis
from httpx import ASGITransport, AsyncClient

from agents import analysis
from agents.analysis import AnalysisOutcome, StepResult
from api import deps, runs
from api.enrichment import service as enrichment_api
from api.enrichment.models import EnrichmentRun
from main import create_app
from mcp_servers.jobpilot_api.client import JobPilotApiError

AUTH = {"Authorization": "Bearer good"}


class FakeClient:
    """The server as the run sees it: a job leaves `unread` once its stack is written."""

    def __init__(self, unread: list[str]) -> None:
        self.token: str | None = None
        self.unread = list(unread)

    def set_token(self, token: str) -> None:
        self.token = token

    async def use_run_token(self) -> None:
        self.token = f"run:{self.token}"

    async def get_account(self) -> dict[str, Any]:
        if self.token not in {"good", "other"}:
            raise JobPilotApiError(401, "invalid token")
        return {"id": "u1" if self.token == "good" else "u2"}

    async def unenriched_jobs(self, limit: int) -> dict[str, Any]:
        jobs = [{"id": job_id, "title": f"Job {job_id}"} for job_id in self.unread[:limit]]
        return {"total": len(self.unread), "jobs": jobs}


def read(job_id: str) -> AnalysisOutcome:
    ok = StepResult(ok=True, note="")
    return AnalysisOutcome(jobId=job_id, steps={"techStack": ok, "details": ok})


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    client = FakeClient([f"j{n}" for n in range(1, 4)])
    monkeypatch.setattr(deps, "client", client)
    monkeypatch.setattr(deps, "_verified", {})
    monkeypatch.setattr(enrichment_api, "client", client)

    async def enrich(
        job_id: str, on_event: Any = None, run_id: str | None = None
    ) -> AnalysisOutcome:
        client.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", enrich)
    return client


@pytest.fixture
async def api(fake: FakeClient) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test/api/runs") as http:
        yield http


async def finish() -> None:
    task = enrichment_api.process.inline
    assert task is not None
    await task


async def current() -> EnrichmentRun:
    found = await enrichment_api.store.current()
    assert found is not None
    return found[0]


async def test_a_run_needs_a_token(api: AsyncClient) -> None:
    assert (await api.post("/enrichment/start")).status_code == 401


async def test_every_unread_job_is_read(api: AsyncClient, fake: FakeClient) -> None:
    assert (await api.post("/enrichment/start", headers=AUTH)).status_code == 202
    await finish()

    run = await current()
    assert (run.status, run.enriched, run.failed, run.remaining) == ("done", 3, 0, 0)
    assert [r.jobId for r in run.results] == ["j1", "j2", "j3"]
    assert run.total == 3
    assert run.atOnce == enrichment_api.PARALLEL_JOBS
    assert fake.unread == []


async def test_it_has_no_cap(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unlike scoring, "all" means all: it keeps asking past one page."""
    fake.unread = [f"j{n}" for n in range(1, 8)]
    monkeypatch.setattr(enrichment_api, "BATCH_SIZE", 2)

    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    assert (await current()).enriched == 7


async def test_a_failing_job_is_tried_once_and_the_rest_still_read(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def enrich(
        job_id: str, on_event: Any = None, run_id: str | None = None
    ) -> AnalysisOutcome:
        if job_id == "j2":
            return AnalysisOutcome(jobId=job_id, error="no job description is stored for this job")
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", enrich)
    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    run = await current()
    assert (run.status, run.enriched, run.failed, run.remaining) == ("done", 2, 1, 1)
    assert run.total == 3


async def test_a_page_of_failures_does_not_end_the_run(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failed jobs stay unread at the head of the listing; the next page asks past them."""
    fake.unread = [f"j{n}" for n in range(1, 6)]
    monkeypatch.setattr(enrichment_api, "BATCH_SIZE", 2)

    async def enrich(
        job_id: str, on_event: Any = None, run_id: str | None = None
    ) -> AnalysisOutcome:
        if job_id in {"j1", "j2"}:
            return AnalysisOutcome(jobId=job_id, error="no job description is stored for this job")
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", enrich)
    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    run = await current()
    assert (run.status, run.enriched, run.failed, run.remaining) == ("done", 3, 2, 2)


async def test_an_exception_in_one_job_does_not_end_the_run(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def enrich(
        job_id: str, on_event: Any = None, run_id: str | None = None
    ) -> AnalysisOutcome:
        if job_id == "j1":
            raise ValueError("the model returned nonsense")
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", enrich)
    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    run = await current()
    assert (run.status, run.enriched, run.failed) == ("done", 2, 1)
    assert "nonsense" in (run.results[0].error or "")


async def test_stop_ends_the_run_after_the_jobs_in_hand(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    in_hand: list[str] = []
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        in_hand.append(job_id)
        if len(in_hand) == enrichment_api.PARALLEL_JOBS:
            started.set()
        await release.wait()
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    await api.post("/enrichment/start", headers=AUTH)
    await started.wait()
    stopped = await api.post("/enrichment/stop", headers=AUTH)
    release.set()
    await finish()

    assert stopped.status_code == 200
    assert in_hand == ["j1", "j2"]
    run = await current()
    assert (run.status, run.enriched, run.remaining) == ("stopped", 2, 1)


async def test_stop_with_no_run_is_refused(api: AsyncClient) -> None:
    assert (await api.post("/enrichment/stop", headers=AUTH)).status_code == 422


async def test_a_second_start_returns_the_run_and_another_account_waits(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        await release.wait()
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    first = (await api.post("/enrichment/start", headers=AUTH)).json()
    again = await api.post("/enrichment/start", headers=AUTH)
    other = await api.post("/enrichment/start", headers={"Authorization": "Bearer other"})
    other_stop = await api.post("/enrichment/stop", headers={"Authorization": "Bearer other"})
    release.set()
    await finish()

    assert again.status_code == 200 and again.json()["id"] == first["id"]
    assert other.status_code == 409
    assert other_stop.status_code == 422


async def test_a_dead_token_ends_the_run(api: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def expired(
        job_id: str, on_event: Any = None, run_id: str | None = None
    ) -> AnalysisOutcome:
        raise JobPilotApiError(401, "expired")

    monkeypatch.setattr(analysis, "enrich", expired)
    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    run = await current()
    assert run.status == "failed" and "expired" in (run.error or "")


async def test_progress_streams_and_ends_with_the_run(api: AsyncClient) -> None:
    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    body = (await api.get("/enrichment/events", headers=AUTH)).text
    kinds = [
        json.loads(line[len("data: ") :])["type"]
        for line in body.splitlines()
        if line.startswith("data: ")
    ]
    # One listing finds all three; a second finds none left.
    assert kinds == ["run_started", "progress"] + ["job_done"] * 3 + ["progress", "run_done"]


# --- chosen jobs: the Process button on one row -------------------------------------


async def test_chosen_jobs_are_the_only_ones_read(api: AsyncClient, fake: FakeClient) -> None:
    started = await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j3", "j1"]})
    assert started.status_code == 202 and started.json()["mode"] == "chosen"
    await finish()

    run = await current()
    assert [r.jobId for r in run.results] == ["j3", "j1"]
    assert (run.status, run.total, run.remaining) == ("done", 2, 1)
    assert fake.unread == ["j2"]


async def test_a_click_during_a_run_queues_the_job_in_it(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        started.set()
        await release.wait()
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    first = (await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j1"]})).json()
    await started.wait()
    again = await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j3", "j1"]})
    release.set()
    await finish()

    # The same run, and the job already in hand is not queued twice.
    assert again.status_code == 200 and again.json()["id"] == first["id"]
    run = await current()
    assert [r.jobId for r in run.results] == ["j1", "j3"]
    assert run.total == 2


async def test_queued_jobs_go_ahead_of_the_listing(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        started.set()
        await release.wait()
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    await api.post("/enrichment/start", headers=AUTH)
    await started.wait()
    await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j3"]})
    release.set()
    await finish()

    assert [r.jobId for r in (await current()).results] == ["j1", "j3", "j2"]


async def test_process_all_during_a_chosen_run_widens_it(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        started.set()
        await release.wait()
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j2"]})
    await started.wait()
    widened = await api.post("/enrichment/start", headers=AUTH)
    release.set()
    await finish()

    assert widened.json()["mode"] == "all"
    run = await current()
    assert sorted(r.jobId for r in run.results) == ["j1", "j2", "j3"]
    assert fake.unread == []


async def test_too_many_chosen_jobs_are_refused(api: AsyncClient) -> None:
    ids = [f"j{n}" for n in range(51)]
    response = await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ids})
    assert response.status_code == 422


# --- the worker: a separate process, shared through Redis ---------------------------


async def started_long_ago(redis: FakeAsyncRedis, run_id: str) -> None:
    """Past the heartbeat deadline, without waiting for it."""
    long_ago = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    await redis.hset(enrichment_api.store.key(run_id, "run"), "startedAt", json.dumps(long_ago))


async def test_a_run_no_worker_heartbeats_for_is_failed_and_the_next_start_runs(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch, redis: FakeAsyncRedis
) -> None:
    """With no worker running, a run would say "running" forever and refuse every click."""

    async def no_worker(run_id: str, token: str) -> None:
        return None

    inline = enrichment_api.process.kiq
    monkeypatch.setattr(enrichment_api.process, "kiq", no_worker)
    first = (await api.post("/enrichment/start", headers=AUTH)).json()
    await started_long_ago(redis, first["id"])

    dead = await current()
    assert (dead.id, dead.status) == (first["id"], "failed")
    assert "worker" in (dead.error or "")
    body = (await api.get("/enrichment/events", headers=AUTH)).text
    assert '"type": "run_done"' in body and '"status": "failed"' in body

    monkeypatch.setattr(enrichment_api.process, "kiq", inline)
    second = await api.post("/enrichment/start", headers=AUTH)
    await finish()

    assert second.status_code == 202 and second.json()["id"] != first["id"]
    assert (await current()).status == "done"


async def test_a_heartbeating_worker_keeps_its_run(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch, redis: FakeAsyncRedis
) -> None:
    release = asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        await release.wait()
        fake.unread.remove(job_id)
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    first = (await api.post("/enrichment/start", headers=AUTH)).json()
    await asyncio.sleep(0.01)
    await started_long_ago(redis, first["id"])
    again = await api.post("/enrichment/start", headers=AUTH)
    release.set()
    await finish()

    assert again.status_code == 200 and again.json()["id"] == first["id"]
    assert (await current()).status == "done"


async def test_a_task_for_a_replaced_run_does_nothing(api: AsyncClient, fake: FakeClient) -> None:
    """A late or redelivered task must not run beside the current run."""
    first = (await api.post("/enrichment/start", headers=AUTH)).json()
    await finish()
    fake.unread = ["j1"]
    await api.post("/enrichment/start", headers=AUTH)
    await finish()

    await enrichment_api.process.original_func(first["id"], "good")

    assert fake.unread == []
    assert len((await current()).results) == 1


async def test_a_finished_run_leaves_nothing_in_redis(
    api: AsyncClient, fake: FakeClient, redis: FakeAsyncRedis
) -> None:
    await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j1"]})
    await finish()

    left = [key async for key in redis.scan_iter(match="jobpilot:*")]
    assert enrichment_api.store.current_key in left
    for key in left:
        assert 0 < await redis.ttl(key) <= runs.KEEP_FINISHED_SECONDS, key


async def test_a_new_run_is_not_deleted_with_the_last_one(
    api: AsyncClient, fake: FakeClient, monkeypatch: pytest.MonkeyPatch, redis: FakeAsyncRedis
) -> None:
    await api.post("/enrichment/start", headers=AUTH)
    await finish()
    release = asyncio.Event()

    async def slow(job_id: str, on_event: Any = None, run_id: str | None = None) -> AnalysisOutcome:
        await release.wait()
        return read(job_id)

    monkeypatch.setattr(analysis, "enrich", slow)
    second = (await api.post("/enrichment/start", headers=AUTH, json={"jobIds": ["j1"]})).json()

    assert await redis.ttl(enrichment_api.store.current_key) > runs.KEEP_FINISHED_SECONDS
    assert (
        await redis.ttl(enrichment_api.store.key(second["id"], "run")) > runs.KEEP_FINISHED_SECONDS
    )
    release.set()
    await finish()
