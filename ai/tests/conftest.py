from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import pytest
from fakeredis import FakeAsyncRedis

import worker
from agents import steps
from api import events
from config import broker, error_log

# Hypothesis resolves this lazily on its first write, so setting it here keeps .hypothesis/ out of the repo.
os.environ.setdefault("HYPOTHESIS_STORAGE_DIRECTORY", str(Path.home() / ".cache" / "hypothesis"))


@pytest.fixture(autouse=True)
def log_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Failures the suite provokes on purpose stay out of the real `logs/errors.jsonl`."""
    path = tmp_path / "errors.jsonl"
    monkeypatch.setattr(error_log, "ERROR_LOG_PATH", path)
    return path


@pytest.fixture(autouse=True)
def redis(monkeypatch: pytest.MonkeyPatch) -> FakeAsyncRedis:
    """An empty in-process Redis per test, so no test reaches the real one."""
    fake = FakeAsyncRedis(decode_responses=True)
    monkeypatch.setattr(broker, "redis", fake)
    return fake


@pytest.fixture(autouse=True)
def inline_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Taskiq worker, in the test's event loop: queuing a run starts its real task at
    once, kept on the task as `inline` so a test can await the run's end."""
    for task in worker.TASKS:

        async def kiq(*args: Any, _task: Any = task, **kwargs: Any) -> None:
            _task.inline = asyncio.create_task(_task.original_func(*args, **kwargs))

        monkeypatch.setattr(task, "kiq", kiq)
        monkeypatch.setattr(task, "inline", None, raising=False)
    # The streams poll Redis; at the real interval every live-stream test waits half a second.
    monkeypatch.setattr(events, "POLL_SECONDS", 0.01)


class StepRecorder:
    """Stands in for the server's step endpoints: every start and finish, in order."""

    def __init__(self) -> None:
        self.changes: list[tuple[str, str, dict[str, Any]]] = []

    async def change_process_step(self, job_id: str, change: dict[str, Any]) -> dict[str, Any]:
        self.changes.append(("process", job_id, change))
        return change

    async def change_match_step(self, job_id: str, change: dict[str, Any]) -> dict[str, Any]:
        self.changes.append(("match", job_id, change))
        return change

    async def change_application_step(
        self, job_id: str, step: str, change: dict[str, Any]
    ) -> dict[str, Any]:
        self.changes.append((step, job_id, change))
        return change

    def states(self, step: str) -> list[str]:
        return [change["state"] for name, _, change in self.changes if name == step]


@pytest.fixture(autouse=True)
def step_records(monkeypatch: pytest.MonkeyPatch) -> StepRecorder:
    """No test reaches a real server to record a step."""
    recorder = StepRecorder()
    monkeypatch.setattr(steps, "client", recorder)
    return recorder
