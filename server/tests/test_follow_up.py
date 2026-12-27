"""A drafted follow-up: stored for you to send, and gone once you decide."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from tests.test_search import add_job

DRAFT = {
    "subject": "Following up on my application",
    "body": "Hello, I applied for the Engineer role.",
    "reason": "No reply since submitting.",
    "modelName": "qwen",
    "promptVersion": 1,
}


async def submitted(client: AsyncClient) -> str:
    job = await add_job(client, "r1", "Engineer")
    application = (await client.post(f"/application/shortlist/{job}")).json()["id"]
    moved = await client.patch(
        f"/application/status/{application}", json={"status": "applied", "confirmedByUser": True}
    )
    assert moved.status_code == 200, moved.text
    return application


async def row(client: AsyncClient) -> dict:
    return (await client.get("/application/tracker")).json()["submitted"][0]


async def test_a_draft_is_shown_until_you_send_it(signed_in: AsyncClient) -> None:
    application = await submitted(signed_in)
    stored = await signed_in.put(f"/application/storeFollowUp/{application}", json=DRAFT)
    assert stored.status_code == 200, stored.text

    before = await row(signed_in)
    assert before["followUpDraft"]["subject"] == DRAFT["subject"]
    # Storing a draft is not sending one.
    assert before["lastActivityNote"] is None

    sent = await signed_in.post(f"/application/resolveFollowUp/{application}", json={"sent": True})
    assert sent.status_code == 200, sent.text
    after = await row(signed_in)
    assert after["followUpDraft"] is None
    assert after["lastActivityNote"] == "Follow-up sent"
    due = datetime.fromisoformat(after["followUpDueAt"]).replace(tzinfo=UTC)
    assert due > datetime.now(UTC) + timedelta(days=6)


async def test_a_discard_records_no_message_sent(signed_in: AsyncClient) -> None:
    application = await submitted(signed_in)
    await signed_in.put(f"/application/storeFollowUp/{application}", json=DRAFT)
    url = f"/application/resolveFollowUp/{application}"
    assert (await signed_in.post(url, json={"sent": False})).status_code == 200
    after = await row(signed_in)
    assert after["followUpDraft"] is None and after["lastActivityNote"] is None
    assert (await signed_in.post(url, json={"sent": True})).status_code == 409


async def test_only_an_open_submitted_application_takes_a_draft(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r2", "Engineer")
    shortlisted = (await signed_in.post(f"/application/shortlist/{job}")).json()["id"]
    url = "/application/storeFollowUp"
    assert (await signed_in.put(f"{url}/{shortlisted}", json=DRAFT)).status_code == 409

    application = await submitted(signed_in)
    await signed_in.put(f"{url}/{application}", json=DRAFT)
    await signed_in.patch(f"/application/status/{application}", json={"status": "rejected"})
    assert (await row(signed_in))["followUpDraft"] is None
    assert (await signed_in.put(f"{url}/{application}", json=DRAFT)).status_code == 409
