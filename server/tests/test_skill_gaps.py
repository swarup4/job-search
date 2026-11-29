"""Skill gaps: missing keywords counted across your scored jobs."""

from __future__ import annotations

from httpx import AsyncClient

from tests.test_search import add_job


def missing(key: str, label: str, near_miss: str | None = None) -> dict:
    return {"key": key, "label": label, "mentions": 1, "evidence": label, "nearMiss": near_miss}


async def scored(client: AsyncClient, ref: str, gaps: list[dict], gate: str | None = None) -> str:
    job = await add_job(client, ref, f"Engineer {ref}")
    response = await client.post(
        "/match/writeMatch",
        json={
            "jobId": job,
            "score": 0 if gate else 60,
            "present": [],
            "missing": gaps,
            "risks": [{"key": gate, "title": "Set aside", "detail": "d"}] if gate else [],
            "modelName": None if gate else "m",
            "gate": gate,
        },
    )
    assert response.status_code == 201, response.text
    return job


async def test_gaps_are_counted_across_jobs_most_asked_first(signed_in: AsyncClient) -> None:
    first = await scored(
        signed_in, "r1", [missing("kubernetes", "Kubernetes"), missing("rag", "RAG")]
    )
    await scored(
        signed_in, "r2", [missing("kubernetes", "Kubernetes", near_miss="Ran EKS clusters")]
    )
    await scored(signed_in, "r3", [missing("kubernetes", "Kubernetes")])
    await signed_in.post(f"/application/shortlist/{first}")

    body = (await signed_in.get("/match/skillGaps")).json()

    assert body["scoredJobs"] == 3
    top, second = body["gaps"]
    assert (top["key"], top["jobs"], top["shortlisted"], top["nearMisses"]) == (
        "kubernetes",
        3,
        1,
        1,
    )
    assert (second["label"], second["jobs"], second["shortlisted"]) == ("RAG", 1, 1)


async def test_gated_matches_are_not_counted(signed_in: AsyncClient) -> None:
    await scored(signed_in, "r1", [missing("go", "Go")])
    await scored(signed_in, "r2", [], gate="gate-location")

    body = (await signed_in.get("/match/skillGaps")).json()

    assert body["scoredJobs"] == 1
    assert [gap["key"] for gap in body["gaps"]] == ["go"]


async def test_the_limit_caps_the_list(signed_in: AsyncClient) -> None:
    await scored(signed_in, "r1", [missing(f"k{n}", f"Skill {n}") for n in range(5)])

    body = (await signed_in.get("/match/skillGaps", params={"limit": 2})).json()
    assert len(body["gaps"]) == 2
