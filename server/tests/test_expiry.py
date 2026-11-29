"""Expired postings: found by the sweep, hidden from the board and Search, kept by
anyone who applied."""

from __future__ import annotations

from httpx import AsyncClient

from tests.test_search import add_job, found

WORKDAY = "https://acme.wd3.myworkdayjobs.com/Careers/job/Pune/Engineer_R1"


async def expire(client: AsyncClient, job_id: str) -> None:
    response = await client.patch(
        f"/job/updateJob/{job_id}", json={"expiredAt": "2026-11-28T10:00:00Z"}
    )
    assert response.status_code == 200, response.text


async def test_an_expired_job_leaves_search_unless_asked_for(signed_in: AsyncClient) -> None:
    await add_job(signed_in, "r1", "Live Engineer")
    gone = await add_job(signed_in, "r2", "Gone Engineer")
    await expire(signed_in, gone)

    assert await found(signed_in) == ["Live Engineer"]
    assert sorted(await found(signed_in, includeExpired=True)) == ["Gone Engineer", "Live Engineer"]


async def test_an_expired_job_leaves_the_new_column(signed_in: AsyncClient) -> None:
    await add_job(signed_in, "r1", "Live Engineer")
    gone = await add_job(signed_in, "r2", "Gone Engineer")
    await expire(signed_in, gone)

    cards = (await signed_in.get("/application/board/new", params={"limit": 50})).json()
    assert [card["title"] for card in cards] == ["Live Engineer"]
    columns = (await signed_in.get("/application/board")).json()["columns"]
    assert columns["new"]["count"] == 1


async def test_a_shortlisted_job_keeps_its_row_once_expired(signed_in: AsyncClient) -> None:
    gone = await add_job(signed_in, "r2", "Gone Engineer")
    await signed_in.post(f"/application/shortlist/{gone}")
    await expire(signed_in, gone)

    shortlist = (await signed_in.get("/application/shortlist")).json()
    assert [row["title"] for row in shortlist] == ["Gone Engineer"]
    detail = (await signed_in.get(f"/job/getJobDetails/{gone}")).json()
    assert detail["expiredAt"] is not None


async def test_the_sweep_is_offered_live_workday_jobs_never_checked_first(
    signed_in: AsyncClient,
) -> None:
    checked = await add_job(signed_in, "r1", "Checked", listingUrl=WORKDAY)
    fresh = await add_job(signed_in, "r2", "Fresh", listingUrl=WORKDAY.replace("R1", "R2"))
    gone = await add_job(signed_in, "r3", "Gone", listingUrl=WORKDAY.replace("R1", "R3"))
    await add_job(signed_in, "r4", "Elsewhere", listingUrl="https://jobs.example/r4")
    await signed_in.patch(f"/job/updateJob/{checked}", json={"checkedAt": "2026-01-01T00:00:00Z"})
    await expire(signed_in, gone)

    rows = (await signed_in.get("/job/expiryCheck", params={"limit": 10})).json()

    assert [row["id"] for row in rows] == [fresh, checked]
    assert rows[0]["listingUrl"] == WORKDAY.replace("R1", "R2")


async def test_a_recent_check_is_not_offered_again(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Checked", listingUrl=WORKDAY)
    await signed_in.patch(f"/job/updateJob/{job}", json={"checkedAt": "2099-01-01T00:00:00Z"})

    assert (await signed_in.get("/job/expiryCheck")).json() == []


async def test_a_deadline_can_be_written_and_read(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    await signed_in.patch(f"/job/updateJob/{job}", json={"deadlineAt": "2026-12-15T00:00:00Z"})

    assert (await signed_in.get(f"/job/getJob/{job}")).json()["deadlineAt"].startswith("2026-12-15")
