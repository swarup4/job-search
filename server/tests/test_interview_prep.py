"""The interview prep pack: stored on your application, read back by job."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.application.models import Application
from tests.test_search import add_job

PACK = {
    "questionGroups": [
        {
            "round": "technical",
            "topic": "RAG",
            "questions": [
                {
                    "question": "How do you evaluate it?",
                    "answer": "Use recall.",
                    "example": "",
                    "source": "acme/questions, MIT",
                    "url": "https://github.com/acme/questions",
                }
            ],
        }
    ],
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
    "research": [
        {"fact": "Acme makes anvils.", "source": "Wikipedia: Acme", "url": "https://example.com/a"}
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
    assert body["questionGroups"] == PACK["questionGroups"]
    assert body["gaps"][0]["requirement"] == "Kubernetes"
    assert body["research"][0]["fact"] == "Acme makes anvils."


async def test_a_round_is_stored_beside_the_others(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/application/shortlist/{job}")
    await signed_in.put(f"/application/prep/{job}", json=PACK)

    def questions(stage: str, topic: str) -> dict[str, Any]:
        group = {"round": stage, "topic": topic, "questions": [{"question": f"{topic}?"}]}
        return {"questionGroups": [group], "modelName": "qwen", "promptVersion": 2}

    await signed_in.put(f"/application/prep/{job}", json=questions("design", "Scaling"))
    # Preparing a round again replaces that round, and only the parts sent with it.
    again = await signed_in.put(
        f"/application/prep/{job}", json={**questions("technical", "Docker"), "gaps": []}
    )

    body = again.json()
    assert [(g["round"], g["topic"]) for g in body["questionGroups"]] == [
        ("design", "Scaling"),
        ("technical", "Docker"),
    ]
    assert body["gaps"] == []
    assert body["stories"] == PACK["stories"] and body["research"] == PACK["research"]
    assert body["promptVersion"] == 2
    assert (await signed_in.get(f"/application/prep/{job}")).json() == body


async def test_a_pack_from_before_the_rounds_is_replaced_whole(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/application/shortlist/{job}")
    old = {**PACK, "questions": ["Why RAG?"], "builtAt": datetime.now(UTC)}
    del old["questionGroups"]
    await Application.get_pymongo_collection().update_one(
        {"jobId": PydanticObjectId(job)}, {"$set": {"interviewPrep": old}}
    )
    # It still loads.
    assert (await signed_in.get(f"/application/prep/{job}")).json()["questionGroups"] == []

    sent = {key: PACK[key] for key in ("questionGroups", "modelName", "promptVersion")}
    body = (await signed_in.put(f"/application/prep/{job}", json=sent)).json()
    assert body["questionGroups"] == PACK["questionGroups"] and body["stories"] == []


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


async def test_completing_a_prep_deletes_it(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.post(f"/application/shortlist/{job}")
    await signed_in.put(f"/application/prep/{job}", json=PACK)

    assert (await signed_in.delete(f"/application/prep/{job}")).status_code == 204
    assert (await signed_in.get(f"/application/prep/{job}")).status_code == 404
    stored = await Application.get_pymongo_collection().find_one({"jobId": PydanticObjectId(job)})
    assert stored["interviewPrep"] is None and stored["status"] == "shortlisted"
    assert stored["steps"]["interviewPrep"]["state"] == "waiting"

    # Nothing left to complete, and it can be prepared again.
    assert (await signed_in.delete(f"/application/prep/{job}")).status_code == 404
    assert (await signed_in.put(f"/application/prep/{job}", json=PACK)).status_code == 200
