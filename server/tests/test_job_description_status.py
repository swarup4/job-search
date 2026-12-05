"""Moving a captured description between raw, parsed and discarded. The status is a
query parameter, not a body."""

from __future__ import annotations

from beanie import PydanticObjectId
from httpx import AsyncClient

TEXT = "Run our Kubernetes clusters and write Terraform for the AWS estate."


async def capture(
    client: AsyncClient, url: str = "https://acme.example/jobs/platform-engineer"
) -> str:
    response = await client.post(
        "/job-description",
        json={
            "url": url,
            "pageTitle": "Platform Engineer at Acme",
            "markdown": TEXT,
            "region": "main",
            "textLength": len(TEXT),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_a_capture_starts_raw_and_can_be_discarded(signed_in: AsyncClient) -> None:
    description_id = await capture(signed_in)
    assert (await signed_in.get(f"/job-description/{description_id}")).json()["status"] == "raw"

    response = await signed_in.patch(
        f"/job-description/status/{description_id}", params={"new_status": "discarded"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "discarded"
    assert "jdText" not in response.json()

    queue = (await signed_in.get("/job-description", params={"status": "raw"})).json()
    assert queue == []
    discarded = (await signed_in.get("/job-description", params={"status": "discarded"})).json()
    assert [row["id"] for row in discarded] == [description_id]


async def test_status_can_move_back(signed_in: AsyncClient) -> None:
    description_id = await capture(signed_in)
    path = f"/job-description/status/{description_id}"

    await signed_in.patch(path, params={"new_status": "parsed"})
    response = await signed_in.patch(path, params={"new_status": "raw"})
    assert response.json()["status"] == "raw"


async def test_an_unknown_description_is_a_404(signed_in: AsyncClient) -> None:
    response = await signed_in.patch(
        f"/job-description/status/{PydanticObjectId()}", params={"new_status": "parsed"}
    )
    assert response.status_code == 404


async def test_a_bad_status_or_id_is_refused(signed_in: AsyncClient) -> None:
    description_id = await capture(signed_in)
    path = f"/job-description/status/{description_id}"

    assert (await signed_in.patch(path, params={"new_status": "archived"})).status_code == 422
    assert (await signed_in.patch(path)).status_code == 422
    assert (
        await signed_in.patch("/job-description/status/not-an-id", params={"new_status": "parsed"})
    ).status_code == 422
    assert (await signed_in.get(f"/job-description/{description_id}")).json()["status"] == "raw"


async def test_setting_status_needs_a_token(client: AsyncClient) -> None:
    response = await client.patch(
        f"/job-description/status/{PydanticObjectId()}", params={"new_status": "parsed"}
    )
    assert response.status_code == 401


async def test_a_read_token_cannot_set_status(signed_in: AsyncClient) -> None:
    description_id = await capture(signed_in)
    token = (await signed_in.post("/account/token", json={"name": "r"})).json()["token"]

    response = await signed_in.patch(
        f"/job-description/status/{description_id}",
        params={"new_status": "discarded"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


async def test_a_second_capture_for_a_described_job_is_a_409(signed_in: AsyncClient) -> None:
    job_id = PydanticObjectId()
    first = await capture(signed_in)
    second = await capture(signed_in, "https://acme.example/jobs/platform-engineer?ref=2")

    assert (await signed_in.post(f"/job-description/link/{first}/{job_id}")).status_code == 200
    response = await signed_in.post(f"/job-description/link/{second}/{job_id}")

    assert response.status_code == 409, response.text
    assert response.json()["detail"] == "that already exists"
