"""P10-05 — an application becomes applied only when its owner says they sent it."""

from __future__ import annotations

from httpx import AsyncClient

from tests.test_board import application_for, make_job, stage


async def _staged(client: AsyncClient) -> dict:
    job_id = await make_job(client, "LLM Engineer", "R1")
    await stage(client, job_id)
    application = await application_for(client, job_id)
    assert application is not None
    return application


async def test_applied_without_the_users_word_is_refused(signed_in: AsyncClient) -> None:
    application = await _staged(signed_in)

    for body in ({"status": "applied"}, {"status": "applied", "confirmedByUser": False}):
        response = await signed_in.patch(f"/application/status/{application['id']}", json=body)
        assert response.status_code == 409, response.text

    after = await application_for(signed_in, application["jobId"])
    assert after is not None
    assert after["status"] == "staged"
    assert after["submittedAt"] is None
    assert after["submittedResumeId"] is None


async def test_a_personal_token_cannot_mark_applied_even_confirmed(
    signed_in: AsyncClient,
) -> None:
    application = await _staged(signed_in)
    token = (await signed_in.post("/account/token", json={"name": "agent"})).json()["token"]

    response = await signed_in.patch(
        f"/application/status/{application['id']}",
        json={"status": "applied", "confirmedByUser": True},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403, response.text
    after = await application_for(signed_in, application["jobId"])
    assert after is not None and after["status"] == "staged"


async def test_the_users_word_marks_it_applied(signed_in: AsyncClient) -> None:
    application = await _staged(signed_in)

    response = await signed_in.patch(
        f"/application/status/{application['id']}",
        json={"status": "applied", "confirmedByUser": True},
    )

    assert response.status_code == 200, response.text
    after = await application_for(signed_in, application["jobId"])
    assert after is not None
    assert after["status"] == "applied"
    assert after["approvedByUser"] is True
    assert after["submittedAt"] is not None
