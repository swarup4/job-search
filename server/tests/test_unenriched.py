"""What an enrichment run reads next: live jobs whose posting has not been read."""

from __future__ import annotations

from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.job import Job
from tests.test_expiry import expire
from tests.test_search import add_job, stack


async def unenriched(client: AsyncClient, limit: int = 50) -> dict[str, object]:
    response = await client.get("/job/unenriched", params={"limit": limit})
    assert response.status_code == 200, response.text
    return response.json()


async def process(client: AsyncClient, job_id: str, state: str = "done") -> None:
    """Runs the job's Process step to `state`, as the AI tier does around its read."""
    await client.post(f"/job/steps/process/{job_id}", json={"state": "running"})
    finish = {"state": state, "error": "boom" if state == "failed" else None}
    response = await client.post(f"/job/steps/process/{job_id}", json=finish)
    assert response.status_code == 200, response.text


async def test_only_unprocessed_jobs_newest_first(signed_in: AsyncClient) -> None:
    await add_job(signed_in, "R1", "Older")
    await add_job(signed_in, "R2", "Newer")
    read = await add_job(signed_in, "R3", "Read")
    await stack(signed_in, read, "Python")
    await process(signed_in, read)
    # Read, and found to name no technology: not read again.
    empty = await add_job(signed_in, "R4", "Names none")
    await stack(signed_in, empty)
    await process(signed_in, empty)

    body = await unenriched(signed_in)
    assert body["total"] == 2
    assert [job["title"] for job in body["jobs"]] == ["Newer", "Older"]


async def test_expired_jobs_are_left_out(signed_in: AsyncClient) -> None:
    await add_job(signed_in, "R1", "Live")
    gone = await add_job(signed_in, "R2", "Gone")
    await expire(signed_in, gone)

    body = await unenriched(signed_in)
    assert [job["title"] for job in body["jobs"]] == ["Live"]


async def test_limit_zero_answers_only_the_count(signed_in: AsyncClient) -> None:
    for n in range(3):
        await add_job(signed_in, f"R{n}", f"Role {n}")

    assert await unenriched(signed_in, limit=0) == {"total": 3, "jobs": []}
    first = (await unenriched(signed_in, limit=2))["jobs"]
    response = await signed_in.get("/job/unenriched", params={"limit": 2, "skip": 2})
    rest = response.json()["jobs"]
    assert len(first) == 2 and len(rest) == 1
    assert {job["id"] for job in first}.isdisjoint(job["id"] for job in rest)


async def test_it_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/job/unenriched")).status_code == 401


async def test_technologies_are_suggested_most_common_first(signed_in: AsyncClient) -> None:
    one = await add_job(signed_in, "R1", "One")
    await stack(signed_in, one, "Python", "FastAPI")
    two = await add_job(signed_in, "R2", "Two")
    await stack(signed_in, two, "python", "Docker")
    gone = await add_job(signed_in, "R3", "Gone")
    await stack(signed_in, gone, "Cobol")
    await expire(signed_in, gone)

    response = await signed_in.get("/job/technologies")
    assert response.status_code == 200, response.text
    names = response.json()
    assert len(names) == 3 and names[0].lower() == "python"
    assert sorted(names[1:]) == ["Docker", "FastAPI"]


async def processed(client: AsyncClient, job_id: str) -> bool:
    return (await client.get(f"/job/getJob/{job_id}")).json()["processed"]


async def test_a_job_is_processed_only_once_its_process_step_is_done(
    signed_in: AsyncClient,
) -> None:
    job_id = await add_job(signed_in, "R1", "Engineer")
    assert await processed(signed_in, job_id) is False

    # A stack saved before the details failed: still unprocessed, so Retry finds it.
    await stack(signed_in, job_id, "Python")
    await process(signed_in, job_id, "failed")
    assert await processed(signed_in, job_id) is False

    await process(signed_in, job_id)
    assert await processed(signed_in, job_id) is True

    # Nothing later sets it back.
    await stack(signed_in, job_id, "Python", "Go")
    await signed_in.patch(f"/job/updateJob/{job_id}", json={"salaryText": "40 LPA"})
    assert await processed(signed_in, job_id) is True


async def test_details_alone_do_not_mark_a_job_processed(signed_in: AsyncClient) -> None:
    """A board can supply work mode or salary itself; only reading the posting counts."""
    job_id = await add_job(signed_in, "R1", "Engineer", workMode="remote")
    await signed_in.patch(f"/job/updateJob/{job_id}", json={"salaryText": "40 LPA"})

    body = await unenriched(signed_in)
    assert [job["id"] for job in body["jobs"]] == [job_id]
    assert body["jobs"][0]["processed"] is False


async def test_a_client_cannot_set_processed(signed_in: AsyncClient) -> None:
    job_id = await add_job(signed_in, "R1", "Engineer")
    await signed_in.patch(f"/job/updateJob/{job_id}", json={"processed": True})
    assert await processed(signed_in, job_id) is False


async def test_a_job_stored_before_the_field_counts_as_unprocessed(
    signed_in: AsyncClient,
) -> None:
    job_id = await add_job(signed_in, "R1", "Engineer")
    jobs = Job.get_pymongo_collection()
    await jobs.update_one({"_id": PydanticObjectId(job_id)}, {"$unset": {"processed": ""}})

    assert [job["id"] for job in (await unenriched(signed_in))["jobs"]] == [job_id]


async def test_a_failed_process_is_listed_with_its_error(signed_in: AsyncClient) -> None:
    job_id = await add_job(signed_in, "R1", "Engineer")
    await process(signed_in, job_id, "failed")

    job = (await unenriched(signed_in))["jobs"][0]
    assert job["steps"]["process"]["state"] == "failed"
    assert job["steps"]["process"]["error"] == "boom"
