"""FR-1.4: the same posting stored twice is one row. The job's hash and the
description's are checked on create, so a re-run or a recapture never adds a copy."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

JOB = {
    "title": "LLM Engineer",
    "company": "Acme",
    "location": "Pune, India",
    "source": "career_page",
}


async def create_job(client: AsyncClient, **fields: Any) -> dict[str, Any]:
    response = await client.post("/job/createJob", json={**JOB, **fields})
    assert response.status_code == 201, response.text
    return response.json()


async def capture(client: AsyncClient, url: str, text: str) -> dict[str, Any]:
    response = await client.post(
        "/job-description",
        json={
            "url": url,
            "pageTitle": "LLM Engineer",
            "markdown": text,
            "region": "main",
            "textLength": len(text),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_a_board_id_is_the_identity_whatever_the_title_says(signed_in: AsyncClient) -> None:
    first = await create_job(signed_in, refId="R-1")
    again = await create_job(signed_in, refId="r-1", title="LLM Engineer (Retitled)")
    other = await create_job(signed_in, refId="R-2")

    assert (first["duplicate"], again["duplicate"], other["duplicate"]) == (False, True, False)
    assert again["id"] == first["id"]
    assert other["id"] != first["id"]


async def test_without_a_board_id_title_company_and_place_decide(signed_in: AsyncClient) -> None:
    first = await create_job(signed_in)
    spaced = await create_job(signed_in, title="  llm engineer ", company="ACME")
    elsewhere = await create_job(signed_in, location="Bengaluru, India")

    assert spaced == {"id": first["id"], "duplicate": True}
    assert elsewhere["duplicate"] is False


async def test_the_same_board_id_on_two_boards_is_two_jobs(signed_in: AsyncClient) -> None:
    first = await create_job(signed_in, refId="R-1")
    other = await create_job(signed_in, refId="R-1", source="linkedin")

    assert other["duplicate"] is False
    assert other["id"] != first["id"]


async def test_a_recaptured_page_is_one_description(signed_in: AsyncClient) -> None:
    first = await capture(signed_in, "https://acme.example/jobs/1", "Build RAG pipelines.")
    anchored = await capture(signed_in, "https://acme.example/jobs/1#apply", "Build RAG pipelines.")

    assert (anchored["id"], anchored["duplicate"]) == (first["id"], True)


async def test_a_changed_page_or_another_page_is_a_new_description(signed_in: AsyncClient) -> None:
    first = await capture(signed_in, "https://acme.example/jobs/1", "Build RAG pipelines.")
    changed = await capture(signed_in, "https://acme.example/jobs/1", "Build agents.")
    shell = await capture(signed_in, "https://acme.example/jobs/2", "Build RAG pipelines.")

    assert changed["duplicate"] is False and shell["duplicate"] is False
    assert len({first["id"], changed["id"], shell["id"]}) == 3
