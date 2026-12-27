"""The follow-up agent drafts or waits, invents nothing, and has no way to send."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from agents import followup
from agents.followup import FollowUpMove, Outcome
from api import deps
from api.followup import service
from main import create_app
from mcp_servers.jobpilot_api.client import JobPilotApiError

NOW = datetime(2026, 12, 27, tzinfo=UTC)
BODY = (
    "Dear hiring team, I applied for the Engineer role at Acme on 10 December 2026 and wanted "
    "to follow up. I remain very interested in the position and would be glad to hear about the "
    "next steps whenever that is convenient for you."
)


def row(key: str = "x1", **over: Any) -> dict[str, Any]:
    return {
        "id": key, "jobId": f"j-{key}", "title": "Engineer", "company": "Acme",
        "status": "viewed", "submittedAt": "2026-12-10T00:00:00Z",
        "followUpDueAt": "2026-12-15T00:00:00Z", **over,
    }  # fmt: skip


def move(action: str, key: str = "a1", body: str = "", subject: str = "") -> FollowUpMove:
    return FollowUpMove(action=action, id=key, subject=subject, body=body, reason="why")


def draft(body: str = BODY, key: str = "a1") -> FollowUpMove:
    return move("draft", key, body, "Engineer application")


class Api:
    def __init__(self, refuse: JobPilotApiError | None = None) -> None:
        self.stored: list[tuple[str, dict[str, Any]]] = []
        self.refuse = refuse
        self.rows = [row()]

    def set_token(self, token: str) -> None: ...

    async def use_run_token(self) -> None: ...

    async def get_account(self) -> dict[str, Any]:
        return {"id": "u1", "name": "A Candidate"}

    async def get_tracker(self) -> dict[str, Any]:
        return {"submitted": self.rows}

    async def get_submitted(self, application_id: str) -> dict[str, Any]:
        return {"postingText": "Build things."}

    async def store_follow_up(self, application_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if self.refuse:
            raise self.refuse
        self.stored.append((application_id, body))
        return body


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> Api:
    fake = Api()
    monkeypatch.setattr(followup, "client", fake)
    return fake


def scripted(monkeypatch: pytest.MonkeyPatch, *moves: FollowUpMove) -> list[str]:
    prompts: list[str] = []
    waiting = list(moves)

    async def generate(shape: type, prompt: str, **_: Any) -> FollowUpMove:
        prompts.append(prompt)
        return waiting.pop(0) if len(waiting) > 1 else waiting[0]

    monkeypatch.setattr(followup, "generate", generate)
    return prompts


async def run(rows: list[dict[str, Any]]) -> list[Outcome]:
    outcomes: list[Outcome] = []
    await followup.follow_up(rows, outcomes.append, NOW)
    return outcomes


def test_only_open_overdue_applications_without_a_draft_are_due() -> None:
    rows = [
        row("late"),
        row("later", followUpDueAt="2026-12-12T00:00:00Z"),
        row("future", followUpDueAt="2027-01-05T00:00:00Z"),
        row("closed", status="rejected"),
        row("drafted", followUpDraft={"subject": "s"}),
        row("never", followUpDueAt=None),
    ]
    assert [r["id"] for r in followup.due(rows, NOW)] == ["later", "late"]


async def test_it_reads_then_drafts_one_and_waits_on_another(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompts = scripted(
        monkeypatch,
        move("read"),
        draft(BODY + " Best regards."),
        move("wait", "a2"),
        move("finish"),
    )

    outcomes = await run([row("x1"), row("x2")])

    assert "Build things." in prompts[1]
    assert [o.outcome for o in outcomes] == ["drafted", "waiting"]
    application, stored = api.stored[0]
    assert application == "x1" and stored["body"].endswith("Best regards,\nA Candidate")
    assert stored["body"].count("regards") == 1


@pytest.mark.parametrize(
    ("body", "said"),
    [
        (BODY + " I have 12 years of experience.", "12"),
        (BODY + " Regards, [Your Name]", "placeholder"),
        (BODY + " See https://example.com", "link"),
        (BODY.replace("Acme", "Initech").replace("Engineer", "Analyst"), "names neither"),
        ("Any news on Acme?", "40 words"),
    ],
    ids=["invented-figure", "placeholder", "link", "wrong-job", "too-short"],
)
async def test_a_bad_draft_is_sent_back_and_never_stored(
    api: Api, monkeypatch: pytest.MonkeyPatch, body: str, said: str
) -> None:
    prompts = scripted(monkeypatch, draft(body))
    outcomes = await run([row()])
    assert api.stored == []
    assert said in prompts[1]
    assert [o.outcome for o in outcomes] == ["undecided"]


async def test_an_application_closed_meanwhile_does_not_end_the_run(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    api.refuse = JobPilotApiError(409, "not open")
    scripted(monkeypatch, draft())
    assert [o.reason for o in await run([row()])] == ["not open"]


async def test_the_run_reports_each_application(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = Api()
    for module in (followup, service, deps):
        monkeypatch.setattr(module, "client", fake)
    monkeypatch.setattr(deps, "_verified", {})

    async def store_usage(*_: Any) -> None: ...

    monkeypatch.setattr(service, "store_usage", store_usage)
    scripted(monkeypatch, move("wait"))
    auth = {"Authorization": "Bearer good"}
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://test/api/runs/followup"
    ) as http:
        started = await http.post("/start", headers=auth)
        assert started.status_code == 202 and started.json()["total"] == 1
        await service.process.inline
        events = (await http.get("/events", headers=auth)).text
        assert '"job_done"' in events and '"waiting"' in events and '"drafted": 0' in events

        fake.rows = []
        assert (await http.post("/start", headers=auth)).status_code == 422
