"""The follow-up agent: goes through applications whose nudge date has passed, reads what
it needs, and for each one drafts a message or decides to wait.

It drafts and stores; it cannot send. There is no mail tool here, and only the user
marks a draft as sent. What it writes about is limited to the application itself:

| guard     | rule                                                               |
|-----------|--------------------------------------------------------------------|
| facts     | it never sees the profile, so it has no experience to claim         |
| numbers   | a figure in the message must be in that application's own record     |
| subject   | the message must name the company or the role                       |
| signature | the user's name, added by code                                     |
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from agents.evidence import flatten
from config.llm import DEFAULT, UNTRUSTED_RULE, as_document, generate
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

FOLLOW_UP_VERSION = 1
MAX_APPLICATIONS = 8
# Beyond one decision each: reads, and a message sent back for a rewrite.
STEPS_EACH = 3
FOLLOW_UP_REPLY = 1_024
DETAIL_CHARS = 3_000

# Nothing left to follow up on.
CLOSED = {"offer", "rejected", "withdrawn", "no_response"}

# The model adds one now and then despite the prompt; code writes the real one.
_SIGN_OFF = re.compile(
    r"\s*\b(?:(?:best|kind|warm) regards|regards|(?:yours )?sincerely|best wishes)[\s,.!]*$",
    re.IGNORECASE,
)

FOLLOW_UP_SYSTEM = f"""You help a candidate follow up on job applications that have gone quiet.

{UNTRUSTED_RULE}

You are given `today`, `applications` (each with an id and its state), `last_result` (what your last action did) and sometimes `details` of one application. Take one action on one application whose state is `open`:

- `read`: see its history, notes and posting. Do this when the list does not say enough to decide.
- `draft`: write the message. `subject` is one line. `body` is 40 to 120 words: greet the hiring team, name the role and company, say when the candidate applied, restate interest, ask about next steps. When the application has reached an interview, thank them for it instead of introducing it.
- `wait`: no message now, for example when something happened in the last few days or a note says the employer gave a date.
- `finish`: when no application is `open`.

`reason` is one short sentence. In a message, never claim experience, skills, achievements, contacts or conversations: you have not been shown any. No placeholders such as [Name], no links, no signature. Leave `subject` and `body` empty for other actions."""


class FollowUpMove(BaseModel):
    action: Literal["read", "draft", "wait", "finish"]
    id: str = Field(max_length=10)
    subject: str = Field(max_length=120)
    body: str = Field(max_length=1_200)
    reason: str = Field(max_length=300)


class Outcome(BaseModel):
    applicationId: str
    jobId: str
    title: str
    company: str
    outcome: Literal["drafted", "waiting", "undecided"]
    reason: str


def due(submitted: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Open applications past their nudge date with no draft waiting, longest overdue first."""
    rows = [
        row
        for row in submitted
        if row["status"] not in CLOSED
        and row.get("followUpDueAt")
        and not row.get("followUpDraft")
        and _date(row["followUpDueAt"]) <= now
    ]
    return sorted(rows, key=lambda row: _date(row["followUpDueAt"]))[:MAX_APPLICATIONS]


async def follow_up(
    rows: list[dict[str, Any]], on_outcome: Callable[[Outcome], None], now: datetime | None = None
) -> None:
    now = now or datetime.now(UTC)
    name = ((await client.get_account()).get("name") or "").strip()
    rows_by_id = {f"a{n}": row for n, row in enumerate(rows, start=1)}
    state = dict.fromkeys(rows_by_id, "open")
    result, details = "", ""

    def settle(key: str, outcome: Literal["drafted", "waiting", "undecided"], reason: str) -> None:
        row = rows_by_id[key]
        state[key] = outcome
        on_outcome(
            Outcome(
                applicationId=row["id"], jobId=row["jobId"], title=row["title"],
                company=row["company"], outcome=outcome, reason=reason,
            )
        )  # fmt: skip

    for _ in range(len(rows) * STEPS_EACH):
        if "open" not in state.values():
            return
        move = await generate(
            FollowUpMove,
            follow_up_prompt(rows_by_id, state, result, details, now),
            system=FOLLOW_UP_SYSTEM,
            max_tokens=FOLLOW_UP_REPLY,
            version=FOLLOW_UP_VERSION,
        )
        if move.action == "finish":
            break
        key = move.id.strip().lower()
        if state.get(key) != "open":
            result = f"{move.id!r} is not an open application. Choose an id whose state is open."
            continue
        row, reason = rows_by_id[key], move.reason.strip()

        if move.action == "read":
            details = await _details(key, row)
            result = f"details of {key} are below; now draft or wait"
        elif move.action == "wait":
            settle(key, "waiting", reason or "Not the time to follow up.")
            result, details = f"{key}: waiting", ""
        else:
            problem = draft_problem(move, row, now)
            if problem:
                result = f"the draft for {key} was refused: {problem}. Write it again."
                continue
            body = f"{_SIGN_OFF.sub('', move.body).strip()}\n\nBest regards,\n{name}".strip()
            try:
                await client.store_follow_up(
                    row["id"],
                    {
                        "subject": " ".join(move.subject.split()), "body": body, "reason": reason,
                        "modelName": DEFAULT.provenance, "promptVersion": FOLLOW_UP_VERSION,
                    },
                )  # fmt: skip
            except JobPilotApiError as error:
                if error.status != 409:
                    raise
                # Its status changed while this ran; the server's answer stands.
                settle(key, "undecided", error.detail)
            else:
                settle(key, "drafted", reason)
            result, details = f"{key}: {state[key]}", ""

    for key, value in list(state.items()):
        if value == "open":
            settle(key, "undecided", "The agent reached no usable decision on this one.")


def follow_up_prompt(
    rows: dict[str, dict[str, Any]],
    state: dict[str, str],
    result: str,
    details: str,
    now: datetime,
) -> str:
    listed = "\n".join(
        f"{key} [{state[key]}] {row['title'][:100]} at {row['company'][:80]}; {_record(row, now)}"
        for key, row in rows.items()
    )
    parts = [
        f"today: {_day(now)}",
        as_document("applications", listed),
        as_document("last_result", result or "(first action)"),
    ]
    if details:
        parts.append(as_document("details", details))
    return "\n\n".join(parts)


def draft_problem(move: FollowUpMove, row: dict[str, Any], now: datetime) -> str | None:
    """What is wrong with a draft, in words the model can act on, or None."""
    text = f"{move.subject}\n{move.body}"
    if not move.subject.strip() or len(move.body.split()) < 25:
        return "it needs a subject and a body of at least 40 words"
    if re.search(r"\[[^\]]*\]|<[^>]*>|\{[^}]*\}", text):
        return "it contains a placeholder"
    if re.search(r"https?://|www\.|\S+@\S+", text):
        return "it contains a link or an address"
    flat = flatten(move.body)
    if flatten(row["company"]) not in flat and flatten(row["title"]) not in flat:
        return "the body names neither the company nor the role as listed"
    known = f"{row['title']} {row['company']} {_record(row, now)} {_day(now)}"
    invented = set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", known))
    if invented:
        return f"the figure {min(invented)} is not in the application's record"
    return None


def _record(row: dict[str, Any], now: datetime) -> str:
    submitted = _date(row["submittedAt"])
    parts = [
        f"status {row['status']}",
        f"submitted {_day(submitted)} ({(now - submitted).days} days ago)",
    ]
    if row.get("lastActivityAt"):
        parts.append(f"last activity {_day(_date(row['lastActivityAt']))}")
    if row.get("lastActivityNote"):
        parts.append(f"note: {row['lastActivityNote'][:200]}")
    return "; ".join(parts)


async def _details(key: str, row: dict[str, Any]) -> str:
    history = "\n".join(
        f"- {_day(_date(change['at']))}: {change['status']}"
        + (f" (round {change['round']})" if change.get("round") else "")
        + (f", {change['note'][:200]}" if change.get("note") else "")
        for change in (row.get("history") or [])[-6:]
    )
    posting = (await client.get_submitted(row["id"])).get("postingText") or "(not stored)"
    return f"{key} history:\n{history or '(none)'}\n\nPosting:\n{posting}"[:DETAIL_CHARS]


def _date(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _day(value: datetime) -> str:
    return f"{value.day} {value:%B %Y}"
