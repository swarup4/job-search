"""The interview prep pack: stored on your application, read back by job."""

from __future__ import annotations

from httpx import AsyncClient

from tests.test_search import add_job

PACK = {
    "questions": ["Walk us through a RAG system you built."],
    "stories": [
        {
            "requirement": "RAG",
            "situation": "Support answers were slow",
            "action": "Built a retrieval pipeline over the docs",
            "result": "Answers in seconds",
            "evidence": "Built a RAG pipeline over 40k support articles",
        }
    ],
    "gaps": [
        {"requirement": "Kubernetes", "answer": "I have run Docker in production; not K8s yet."}
    ],
    "modelName": "qwen",
    "promptVersion": 1,
}


async def test_a_pack_is_stored_and_read_back(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/application/shortlist/{job}")

    stored = await signed_in.put(f"/application/prep/{job}", json=PACK)
    assert stored.status_code == 200, stored.text
    assert stored.json()["builtAt"] is not None

    body = (await signed_in.get(f"/application/prep/{job}")).json()
    assert body["stories"][0]["evidence"] == PACK["stories"][0]["evidence"]
    assert body["gaps"][0]["requirement"] == "Kubernetes"


async def test_no_application_means_no_pack(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    assert (await signed_in.put(f"/application/prep/{job}", json=PACK)).status_code == 404
    assert (await signed_in.get(f"/application/prep/{job}")).status_code == 404


async def test_a_pack_not_built_yet_is_404(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/application/shortlist/{job}")
    assert (await signed_in.get(f"/application/prep/{job}")).status_code == 404


async def test_job_details_carry_the_application_status(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    assert (await signed_in.get(f"/job/getJobDetails/{job}")).json()["applicationStatus"] is None

    await signed_in.post(f"/application/shortlist/{job}")
    detail = (await signed_in.get(f"/job/getJobDetails/{job}")).json()
    assert detail["applicationStatus"] == "shortlisted"
