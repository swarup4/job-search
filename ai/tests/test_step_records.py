"""Every AI step is started on the server before its call and finished after, and a
refused record never costs the work it describes."""

from __future__ import annotations

from typing import Any

import pytest

from agents import matching, steps
from api.interview import service as interview_api
from api.tailoring import service as tailoring_api
from config.errors import Conflict
from mcp_servers.jobpilot_api.client import JobPilotApiError
from tests.conftest import StepRecorder


async def test_a_refused_record_is_logged_not_raised(step_records: StepRecorder) -> None:
    async def busy(change: dict[str, Any]) -> None:
        raise JobPilotApiError(409, "steps.process is running")

    assert await steps.start(busy) is False


async def test_a_dead_token_still_ends_the_run() -> None:
    async def expired(change: dict[str, Any]) -> None:
        raise JobPilotApiError(401, "expired")

    with pytest.raises(JobPilotApiError):
        await steps.start(expired)


async def test_an_error_is_cut_to_the_servers_limit(step_records: StepRecorder) -> None:
    await steps.finish(steps.process("j1"), error="x" * 900)
    assert len(step_records.changes[0][2]["error"]) == steps.MAX_ERROR


async def test_match_is_recorded_around_the_compare(
    monkeypatch: pytest.MonkeyPatch, step_records: StepRecorder
) -> None:
    async def compare(job_id: str, brief: Any = None) -> dict[str, Any]:
        assert step_records.states("match") == ["running"]
        return {"score": 70}

    monkeypatch.setattr(matching, "_rectify", compare)
    await matching.rectify("j1", run_id="run-2")
    assert step_records.changes[0] == ("match", "j1", {"state": "running", "runId": "run-2"})
    assert step_records.states("match") == ["running", "done"]


async def test_a_gated_match_is_done_with_its_reason(
    monkeypatch: pytest.MonkeyPatch, step_records: StepRecorder
) -> None:
    async def gated(job_id: str, brief: Any = None) -> dict[str, Any]:
        return {"score": 0, "gate": "gate-location"}

    monkeypatch.setattr(matching, "_rectify", gated)
    await matching.rectify("j1")
    assert step_records.changes[-1][2] == {"state": "done", "note": "not compared: gate-location"}


async def test_a_failed_compare_fails_match(
    monkeypatch: pytest.MonkeyPatch, step_records: StepRecorder
) -> None:
    async def broken(job_id: str, brief: Any = None) -> dict[str, Any]:
        raise matching.NoDescription("nothing to score")

    monkeypatch.setattr(matching, "_rectify", broken)
    with pytest.raises(matching.NoDescription):
        await matching.rectify("j1")
    assert step_records.changes[-1][2]["error"] == "NoDescription: nothing to score"


async def test_tailor_is_recorded(
    monkeypatch: pytest.MonkeyPatch, step_records: StepRecorder
) -> None:
    async def tailor(job_id: str) -> dict[str, Any]:
        return {"version": 1}

    monkeypatch.setattr(tailoring_api.tailoring, "tailor", tailor)
    await tailoring_api.tailor("j1")
    assert step_records.states("tailor") == ["running", "done"]


async def test_a_refused_tailor_fails_its_step_with_the_reason(
    monkeypatch: pytest.MonkeyPatch, step_records: StepRecorder
) -> None:
    async def gate(job_id: str) -> dict[str, Any]:
        raise tailoring_api.SelectionGateNotPassed("choose keywords first")

    monkeypatch.setattr(tailoring_api.tailoring, "tailor", gate)
    with pytest.raises(Conflict):
        await tailoring_api.tailor("j1")
    assert step_records.changes[-1][2]["error"] == "choose keywords first"


async def test_interview_prep_is_recorded(
    monkeypatch: pytest.MonkeyPatch, step_records: StepRecorder
) -> None:
    async def build(job_id: str, stage: str) -> dict[str, Any]:
        return {"questionGroups": []}

    monkeypatch.setattr(interview_api.interview, "build_prep", build)
    await interview_api.build("j1", "design")
    assert step_records.states("interviewPrep") == ["running", "done"]
