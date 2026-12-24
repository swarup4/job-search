"""The Analyze button: what each step may write, that one failure spares the rest, and
the endpoint that runs it."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from agents import analysis, matching
from agents.details import JobDetails, verify_details
from api import deps
from api.analysis import service as analysis_api
from config import broker
from main import create_app
from mcp_servers.jobpilot_api.client import JobPilotApiError
from tests.conftest import StepRecorder

JD = (
    "## LLM Engineer\n\n"
    "Build RAG pipelines on AWS. You bring 6-10 years of experience.\n\n"
    "This is a hybrid role in Bengaluru, full-time. <b>Apply</b> now."
)


class FakeClient:
    def __init__(
        self, job: dict[str, Any] | None = None, description: dict[str, Any] | None = None
    ) -> None:
        self.job = job or {
            "id": "j1",
            "title": "LLM Engineer",
            "company": "Acme",
            "jobType": "full_time",
        }
        self.description = description if description is not None else {"id": "d1", "jdText": JD}
        self.match: dict[str, Any] | None = None
        self.job_updates: list[dict[str, Any]] = []
        # What the match step was handed: None means it read the posting itself.
        self.rectified_with: list[list[Any] | None] = []
        # How many times the posting was read into a brief.
        self.briefs_read = 0

    async def get_job(self, job_id: str) -> dict[str, Any]:
        return self.job

    async def get_description_for_job(self, job_id: str) -> dict[str, Any] | None:
        return self.description or None

    async def get_match(self, job_id: str) -> dict[str, Any]:
        if self.match is None:
            raise JobPilotApiError(404, "no match")
        return self.match

    async def update_job(self, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.job_updates.append(payload)
        return {}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    client = FakeClient()
    monkeypatch.setattr(analysis, "client", client)

    async def ensure_brief(description: dict[str, Any]) -> matching.Brief:
        client.briefs_read += 1
        return matching.Brief(
            requirements=[
                matching.Requirement(
                    key="aws", label="AWS", kind="tech", mentions=1, evidence="AWS"
                ),
                matching.Requirement(
                    key="6-10-years",
                    label="6-10 years",
                    kind="qualification",
                    mentions=1,
                    evidence="x",
                ),
                matching.Requirement(
                    key="rag", label="RAG", kind="tech", mentions=1, evidence="RAG"
                ),
            ],
            # What the brief call verified against the posting: the experience and the
            # work mode it states. The job type is the board's, already on the job.
            experience="6-10 years",
            workMode="hybrid",
            jobType="contract",
        )

    async def rectify(
        job_id: str, brief: matching.Brief | None = None, run_id: str | None = None
    ) -> dict[str, Any]:
        client.rectified_with.append(brief.requirements if brief else None)
        return {"score": 72, "present": [{"label": "AWS"}], "missing": [{"label": "RAG"}]}

    monkeypatch.setattr(matching, "ensure_brief", ensure_brief)
    monkeypatch.setattr(matching, "rectify", rectify)
    return client


# --- pure helpers -----------------------------------------------------------------


def test_only_what_the_posting_says_is_kept() -> None:
    kept = verify_details(
        JobDetails(experience="6-10 years", salary="40 LPA", workMode="hybrid", jobType="contract"),
        JD,
    )
    assert kept.experience == "6-10 years"
    # Not in the text: an invented salary, and a job type the page contradicts.
    assert kept.salary is None
    assert kept.jobType is None
    assert kept.workMode == "hybrid"


def test_a_fragment_of_another_number_is_not_a_detail() -> None:
    """ "5" sits inside "50" and "10" inside "6-10": too short to prove anything."""
    text = "A team of 50 engineers. 6-10 years of experience."
    kept = verify_details(JobDetails(experience="5", salary="10"), text)
    assert (kept.experience, kept.salary) == (None, None)
    assert verify_details(JobDetails(experience="0 years"), text).experience is None


def test_a_work_mode_needs_a_word_that_says_so() -> None:
    kept = verify_details(JobDetails(workMode="remote"), "Bengaluru office, Monday to Friday.")
    assert kept.workMode is None


# --- one job ------------------------------------------------------------------------


async def test_every_step_writes_its_own_field(fake: FakeClient) -> None:
    outcome = await analysis.analyze("j1")

    assert outcome.score == 72
    assert all(step.ok for step in outcome.steps.values()), outcome.steps
    # Only the technologies, and the match reuses the same brief.
    assert {"techStack": ["AWS", "RAG"]} in fake.job_updates
    assert [len(handed or []) for handed in fake.rectified_with] == [3]


async def test_the_posting_is_read_once_and_nothing_is_embedded(fake: FakeClient) -> None:
    """CE-03 and CE-06: one brief feeds the stack, the details and the match, and no
    step buys a vector that nothing reads."""
    outcome = await analysis.analyze("j1")

    assert fake.briefs_read == 1
    assert list(outcome.steps) == ["techStack", "details", "match"]


async def test_details_never_overwrite_what_the_board_gave(fake: FakeClient) -> None:
    await analysis.analyze("j1")
    # jobType came from the board, so the brief's reading of it is not written.
    assert {"experienceBand": "6-10 years", "workMode": "hybrid"} in fake.job_updates
    assert not any("jobType" in update for update in fake.job_updates)


async def test_a_job_already_matched_is_skipped_whole(fake: FakeClient) -> None:
    fake.match = {"score": 64}
    fake.job["techStack"] = ["AWS"]
    outcome = await analysis.analyze("j1")
    assert outcome.skipped == "already analyzed"
    assert outcome.score == 64
    assert outcome.steps == {}
    assert fake.briefs_read == 0 and fake.job_updates == []


async def test_a_matched_job_without_a_stack_gets_only_the_stack(fake: FakeClient) -> None:
    """Jobs analyzed before the tech stack existed: one brief, no second match."""
    fake.match = {"score": 64}
    outcome = await analysis.analyze("j1")

    assert outcome.skipped is None
    assert outcome.steps["techStack"].note == "2 technologies"
    assert outcome.steps["match"].note == "already matched"
    assert fake.rectified_with == []
    assert outcome.score == 64


async def test_a_stack_already_read_is_not_written_again(fake: FakeClient) -> None:
    """An empty stack is an answer too — a posting that names no technology. The brief
    is still fetched, because the match needs it, and handed on."""
    fake.job["techStack"] = []
    fake.job["processed"] = True
    outcome = await analysis.analyze("j1")

    assert outcome.steps["techStack"].note == "already read"
    assert [len(handed or []) for handed in fake.rectified_with] == [3]
    assert not any("techStack" in update for update in fake.job_updates)


async def test_known_details_are_left_alone(fake: FakeClient) -> None:
    fake.job.update(
        experienceBand="8 years",
        salaryText="₹40 LPA",
        workMode="remote",
        deadlineAt="2026-12-15T00:00:00",
    )
    outcome = await analysis.analyze("j1")
    assert outcome.steps["details"].note == "all details already known"
    assert not any("experienceBand" in update for update in fake.job_updates)


async def test_a_job_without_a_description_is_reported_not_analyzed(fake: FakeClient) -> None:
    fake.description = {}
    outcome = await analysis.analyze("j1")
    assert outcome.error is not None
    assert outcome.steps == {}


async def test_one_failing_step_spares_the_others(
    fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The brief cannot be read: the stack step fails, the details step says why it
    wrote nothing, and the match still runs — it reads the posting itself."""

    async def down(description: dict[str, Any]) -> matching.Brief:
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(matching, "ensure_brief", down)
    outcome = await analysis.analyze("j1")
    assert outcome.steps["techStack"].ok is False
    assert "model unavailable" in (outcome.steps["techStack"].note or "")
    assert outcome.steps["details"].note == "the posting could not be read"
    assert outcome.steps["match"].ok and fake.rectified_with == [None]


async def test_a_dead_token_stops_the_job(
    fake: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refused(description_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        raise JobPilotApiError(401, "expired")

    monkeypatch.setattr(fake, "update_job", refused)
    with pytest.raises(JobPilotApiError):
        await analysis.analyze("j1")


# --- enrich: the first two steps alone -----------------------------------------------


async def test_enrich_fills_the_fields_and_makes_no_match(fake: FakeClient) -> None:
    outcome = await analysis.enrich("j1")

    assert set(outcome.steps) == {"techStack", "details"}
    assert all(step.ok for step in outcome.steps.values())
    assert {"techStack": ["AWS", "RAG"]} in fake.job_updates
    assert fake.rectified_with == []
    assert fake.briefs_read == 1


async def test_enrich_skips_a_processed_job(fake: FakeClient) -> None:
    fake.job["techStack"] = []
    fake.job["processed"] = True
    outcome = await analysis.enrich("j1")

    assert outcome.skipped == "already processed"
    assert fake.briefs_read == 0 and fake.job_updates == []


async def test_a_job_read_before_the_flag_is_marked_not_reread(
    fake: FakeClient, step_records: StepRecorder
) -> None:
    """Finishing its Process step is what marks it; the stack is not written again."""
    fake.job["techStack"] = ["Kafka"]
    outcome = await analysis.enrich("j1")

    assert outcome.steps["techStack"].note == "already read"
    assert all("techStack" not in update for update in fake.job_updates)
    assert step_records.states("process") == ["running", "done"]


async def test_enrich_reports_a_job_with_no_description(fake: FakeClient) -> None:
    fake.description = {}
    outcome = await analysis.enrich("j1")
    assert outcome.error is not None and outcome.steps == {}


# --- the endpoint -------------------------------------------------------------------


class ApiFake:
    def __init__(self) -> None:
        self.token: str | None = None
        self.new_jobs = [{"id": "n1"}, {"id": "n2"}]

    def set_token(self, token: str) -> None:
        self.token = token

    async def use_run_token(self) -> None:
        self.token = f"run:{self.token}"

    async def get_account(self) -> dict[str, Any]:
        if self.token not in {"good": 1, "other": 1}:
            raise JobPilotApiError(401, "invalid token")
        return {"id": "u1" if self.token == "good" else "u2"}

    async def list_unscored_jobs(self, limit: int) -> list[dict[str, Any]]:
        return self.new_jobs[:limit]


@pytest.fixture
async def api(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[AsyncClient, asyncio.Event, list]]:
    fake_api = ApiFake()
    monkeypatch.setattr(deps, "client", fake_api)
    monkeypatch.setattr(deps, "_verified", {})
    monkeypatch.setattr(analysis_api, "client", fake_api)

    release = asyncio.Event()
    seen: list[list[str]] = []

    async def analyze_many(take, on_result=None, at_once=2, on_event=None, run_id=None):
        await release.wait()
        taken: list[str] = []
        seen.append(taken)
        while (job_id := await take()) is not None:
            taken.append(job_id)
            on_event({"type": "step_started", "jobId": job_id, "step": "details"})
            on_event({"type": "step", "jobId": job_id, "step": "details", "ok": True, "note": "x"})
            on_result(analysis.AnalysisOutcome(jobId=job_id, score=60))

    monkeypatch.setattr(analysis, "analyze_many", analyze_many)
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test/api/runs") as http:
        yield http, release, seen


async def finish() -> None:
    task = analysis_api.process.inline
    assert task is not None
    await task


GOOD = {"Authorization": "Bearer good"}


async def test_one_job_from_its_card(api) -> None:
    http, release, _ = api
    started = await http.post("/analysis/start", json={"jobIds": ["j9"]}, headers=GOOD)
    assert started.status_code == 202, started.text
    assert started.json()["jobIds"] == ["j9"]

    release.set()
    await finish()
    run = (await analysis_api.store.current())[0].model_dump(mode="json")
    assert run["status"] == "done"
    assert [r["jobId"] for r in run["results"]] == ["j9"]


async def test_the_newest_new_jobs_in_bulk(api) -> None:
    http, release, seen = api
    started = await http.post("/analysis/start", json={"newest": 2}, headers=GOOD)
    assert started.json()["jobIds"] == ["n1", "n2"]
    release.set()
    await finish()
    assert seen == [["n1", "n2"]]


async def test_exactly_one_way_to_choose_jobs(api) -> None:
    http, _, _ = api
    for body in ({}, {"jobIds": ["a"], "newest": 3}, {"newest": 500}):
        assert (await http.post("/analysis/start", json=body, headers=GOOD)).status_code == 422


async def test_one_run_at_a_time_and_a_second_start_joins_it(api) -> None:
    """Yours already running: the start answers that run, so the page follows it."""
    http, release, _ = api
    first = (await http.post("/analysis/start", json={"jobIds": ["j1"]}, headers=GOOD)).json()
    again = await http.post("/analysis/start", json={"jobIds": ["j2"]}, headers=GOOD)
    other = await http.post(
        "/analysis/start", json={"jobIds": ["j3"]}, headers={"Authorization": "Bearer other"}
    )
    release.set()
    await finish()

    assert again.status_code == 200 and again.json()["id"] == first["id"]
    assert other.status_code == 409


async def test_a_job_clicked_while_a_run_is_going_joins_its_queue(api) -> None:
    http, release, seen = api
    await http.post("/analysis/start", json={"jobIds": ["j1"]}, headers=GOOD)
    queued = await http.post("/analysis/start", json={"jobIds": ["j2"]}, headers=GOOD)
    twice = await http.post("/analysis/start", json={"jobIds": ["j2"]}, headers=GOOD)
    release.set()
    await finish()

    assert queued.status_code == 200
    assert queued.json()["jobIds"] == twice.json()["jobIds"] == ["j1", "j2"]
    assert seen == [["j1", "j2"]]
    events = parse_stream((await http.get("/analysis/events", headers=GOOD)).text)
    assert [data["jobIds"] for _, kind, data in events if kind == "queued"] == [["j2"]]


async def test_a_job_clicked_as_the_run_ends_gets_a_run_of_its_own(api) -> None:
    """The run has had its last look at the queue but still says "running"."""
    http, release, seen = api
    first = (await http.post("/analysis/start", json={"jobIds": ["j1"]}, headers=GOOD)).json()
    await broker.redis.set(analysis_api.store.key(first["id"], "closed"), "1")
    ending = analysis_api.process.inline

    click = asyncio.create_task(http.post("/analysis/start", json={"jobIds": ["j2"]}, headers=GOOD))
    await asyncio.sleep(0.02)
    release.set()
    second = await click
    await ending
    await finish()

    assert second.status_code == 202 and second.json()["id"] != first["id"]
    assert seen == [["j1"], ["j2"]]


async def test_a_job_queued_mid_run_takes_a_free_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    """It does not wait for the slow job already in hand, and no more than `at_once` run."""
    monkeypatch.setattr(analysis, "QUEUE_CHECK_SECONDS", 0.005)
    slow = asyncio.Event()
    waiting, done, most = ["slow"], [], 0
    in_hand: set[str] = set()

    async def analyze(job_id: str, on_event: Any, run_id: str | None) -> analysis.AnalysisOutcome:
        nonlocal most
        in_hand.add(job_id)
        most = max(most, len(in_hand))
        await (slow.wait() if job_id == "slow" else asyncio.sleep(0))
        in_hand.remove(job_id)
        return analysis.AnalysisOutcome(jobId=job_id)

    async def take() -> str | None:
        return waiting.pop(0) if waiting else None

    monkeypatch.setattr(analysis, "analyze", analyze)
    run = asyncio.create_task(analysis.analyze_many(take, lambda o: done.append(o.jobId)))
    await asyncio.sleep(0.01)
    waiting.extend(["a", "b", "c"])
    async with asyncio.timeout(2):
        while len(done) < 3:
            await asyncio.sleep(0.005)
    assert done == ["a", "b", "c"] and most == 2
    slow.set()
    await run
    assert done[-1] == "slow"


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


async def test_every_step_is_streamed_and_the_stream_ends_with_the_run(api) -> None:
    http, release, _ = api
    await http.post("/analysis/start", json={"jobIds": ["j9"]}, headers=GOOD)
    release.set()
    await finish()

    response = await http.get("/analysis/events", headers=GOOD)

    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_stream(response.text)
    assert [kind for _, kind, _ in events] == [
        "run_started", "step_started", "step", "job_done", "run_done",
    ]  # fmt: skip
    # The first event is the run itself — how a page finds its latest run.
    assert events[0][2]["run"]["jobIds"] == ["j9"]
    assert events[3][2]["score"] == 60
    done = events[-1][2]
    assert (done["status"], done["error"], done["finishedAt"] is not None) == ("done", None, True)


async def test_events_from_before_the_stream_opened_are_marked_replay(api) -> None:
    """A page joining late shows them, but does not announce them again."""
    http, release, _ = api
    await http.post("/analysis/start", json={"jobIds": ["j9"]}, headers=GOOD)
    release.set()
    await finish()

    events = parse_stream((await http.get("/analysis/events", headers=GOOD)).text)

    assert all(data["replay"] for _, _, data in events)


async def test_a_reconnect_resumes_after_the_last_event_seen(api) -> None:
    http, release, _ = api
    await http.post("/analysis/start", json={"jobIds": ["j9"]}, headers=GOOD)
    release.set()
    await finish()

    response = await http.get("/analysis/events", headers={**GOOD, "Last-Event-ID": "2"})

    assert [kind for _, kind, _ in parse_stream(response.text)] == ["job_done", "run_done"]


async def test_another_account_cannot_follow_the_run(api) -> None:
    http, release, _ = api
    await http.post("/analysis/start", json={"jobIds": ["j9"]}, headers=GOOD)
    release.set()
    await finish()

    response = await http.get("/analysis/events", headers={"Authorization": "Bearer other"})

    assert response.status_code == 204


async def test_needs_a_token(api) -> None:
    http, _, _ = api
    assert (await http.post("/analysis/start", json={"newest": 1})).status_code == 401


async def test_a_captured_job_fills_only_what_it_lacks(fake: FakeClient) -> None:
    """A capture already wrote the stack and the details the page states. Analyze copies
    across whatever the stored brief has that the job does not, with no model call."""
    fake.job.update(techStack=["AWS"], experienceBand="6-10 years")
    outcome = await analysis.analyze("j1")

    assert outcome.steps["techStack"].note == "already read"
    assert outcome.steps["details"].note == "filled workMode"
    assert outcome.steps["match"].ok


async def test_two_scorings_of_one_job_share_one_run(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    release = asyncio.Event()

    async def slow(job_id: str, brief: Any = None) -> dict[str, Any]:
        calls.append(job_id)
        await release.wait()
        return {"jobId": job_id, "score": 70}

    monkeypatch.setattr(matching, "_rectify", slow)
    first = asyncio.create_task(matching.rectify("j1"))
    second = asyncio.create_task(matching.rectify("j1"))
    other = asyncio.create_task(matching.rectify("j2"))
    await asyncio.sleep(0)
    release.set()

    assert await first == await second == {"jobId": "j1", "score": 70}
    assert (await other)["jobId"] == "j2"
    assert calls == ["j1", "j2"]
    assert matching._in_flight == {}


# --- the Process step record -------------------------------------------------------


async def test_enrich_records_process_around_the_read(
    fake: FakeClient, step_records: StepRecorder
) -> None:
    await analysis.enrich("j1", run_id="run-1")
    assert step_records.changes[0] == ("process", "j1", {"state": "running", "runId": "run-1"})
    assert step_records.states("process") == ["running", "done"]


async def test_a_failed_details_write_fails_process_with_its_error(
    fake: FakeClient, step_records: StepRecorder
) -> None:
    async def refuse(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if "techStack" not in payload:
            raise JobPilotApiError(422, "salaryText too long")
        return {}

    fake.update_job = refuse  # type: ignore[method-assign]
    await analysis.enrich("j1")

    assert step_records.states("process") == ["running", "failed"]
    error = step_records.changes[-1][2]["error"]
    assert error.startswith("details:") and "salaryText too long" in error


async def test_no_description_fails_process(fake: FakeClient, step_records: StepRecorder) -> None:
    fake.description = {}
    await analysis.enrich("j1")
    assert step_records.changes[-1][2] == {
        "state": "failed",
        "error": "no job description is stored for this job",
        "note": None,
    }


async def test_a_processed_job_records_no_process_step(
    fake: FakeClient, step_records: StepRecorder
) -> None:
    fake.job["processed"] = True
    fake.job["techStack"] = ["AWS"]
    await analysis.analyze("j1")
    assert step_records.states("process") == []
