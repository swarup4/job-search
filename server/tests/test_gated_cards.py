"""A gated job reads as set aside, with its reason, wherever a card shows it."""

from __future__ import annotations

from httpx import AsyncClient

from tests.test_search import add_job

REASON = {"key": "gate-eligibility", "title": "Needs a security clearance", "detail": "d"}


async def gate(client: AsyncClient, job_id: str) -> None:
    response = await client.post(
        "/match/writeMatch",
        json={
            "jobId": job_id,
            "score": 0,
            "present": [],
            "missing": [],
            "risks": [REASON],
            "modelName": None,
            "gate": "gate-eligibility",
        },
    )
    assert response.status_code == 201, response.text


async def test_the_new_column_carries_the_gate_and_its_reason(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer", deadlineAt="2026-12-15T00:00:00Z")
    await gate(signed_in, job)

    card = (await signed_in.get("/application/board/new", params={"limit": 5})).json()[0]
    assert (card["gate"], card["risk"]) == ("gate-eligibility", "Needs a security clearance")
    assert card["deadlineAt"].startswith("2026-12-15")


async def test_search_shortlist_and_details_carry_the_gate(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await gate(signed_in, job)
    await signed_in.post(f"/application/shortlist/{job}")

    hit = (await signed_in.post("/job/search", json={})).json()["jobs"][0]
    assert hit["gate"] == "gate-eligibility"
    row = (await signed_in.get("/application/shortlist")).json()[0]
    assert (row["gate"], row["risk"]) == ("gate-eligibility", "Needs a security clearance")
    detail = (await signed_in.get(f"/job/getJobDetails/{job}")).json()
    assert detail["match"]["gate"] == "gate-eligibility"


async def test_a_scored_job_has_no_gate(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    response = await signed_in.post(
        "/match/writeMatch",
        json={
            "jobId": job,
            "score": 70,
            "present": [],
            "missing": [],
            "risks": [],
            "modelName": "m",
        },
    )
    assert response.status_code == 201, response.text

    card = (await signed_in.get("/application/board/new", params={"limit": 5})).json()[0]
    assert card["gate"] is None and card["score"] == 70


async def test_a_gated_job_is_not_waiting_on_keywords(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await gate(signed_in, job)

    badges = (await signed_in.get("/status")).json()["badges"]
    assert badges["keywordSelections"] == 0 and badges["nextJobId"] is None
    card = (await signed_in.get("/application/board/new", params={"limit": 5})).json()[0]
    assert card["reviewState"] == "skipped"
    hit = (await signed_in.post("/job/search", json={})).json()["jobs"][0]
    assert hit["risk"] == "Needs a security clearance"
