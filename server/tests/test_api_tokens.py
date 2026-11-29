"""Personal access tokens: read-only, revocable, and only made from a session."""

from __future__ import annotations

from httpx import AsyncClient

TARGETS = {"roles": ["GenAI Engineer"], "locations": ["Bengaluru"]}


async def _token(client: AsyncClient, name: str = "claude code") -> dict:
    response = await client.post("/account/token", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _with(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_creating_needs_a_session(client: AsyncClient) -> None:
    assert (await client.post("/account/token", json={"name": "x"})).status_code == 401


async def test_the_secret_is_shown_once(signed_in: AsyncClient) -> None:
    created = await _token(signed_in)
    assert created["token"].startswith("jp_pat_")
    assert created["scope"] == "read"

    listed = (await signed_in.get("/account/token")).json()
    assert [row["id"] for row in listed] == [created["id"]]
    assert "token" not in listed[0]
    assert "tokenHash" not in listed[0]


async def test_a_token_reads_its_owners_data(signed_in: AsyncClient) -> None:
    await signed_in.put("/preference", json=TARGETS)
    token = (await _token(signed_in))["token"]

    response = await signed_in.get("/preference", headers=_with(token))
    assert response.status_code == 200, response.text
    assert response.json()["roles"] == TARGETS["roles"]

    listed = (await signed_in.get("/account/token")).json()
    assert listed[0]["lastUsedAt"] is not None


async def test_a_token_may_post_a_search(signed_in: AsyncClient) -> None:
    token = (await _token(signed_in))["token"]
    response = await signed_in.post("/job/search", json={}, headers=_with(token))
    assert response.status_code == 200, response.text


async def test_a_token_cannot_write(signed_in: AsyncClient) -> None:
    token = (await _token(signed_in))["token"]
    response = await signed_in.put("/preference", json=TARGETS, headers=_with(token))
    assert response.status_code == 403
    assert (await signed_in.get("/preference")).json()["updatedAt"] is None


async def test_a_token_cannot_manage_tokens(signed_in: AsyncClient) -> None:
    created = await _token(signed_in)
    headers = _with(created["token"])

    assert (
        await signed_in.post("/account/token", json={"name": "y"}, headers=headers)
    ).status_code == 403
    assert (await signed_in.get("/account/token", headers=headers)).status_code == 403
    assert (
        await signed_in.delete(f"/account/token/{created['id']}", headers=headers)
    ).status_code == 403


async def test_a_revoked_token_is_refused(signed_in: AsyncClient) -> None:
    created = await _token(signed_in)
    assert (await signed_in.delete(f"/account/token/{created['id']}")).status_code == 204

    response = await signed_in.get("/preference", headers=_with(created["token"]))
    assert response.status_code == 401
    assert (await signed_in.get("/account/token")).json() == []
    assert (await signed_in.delete(f"/account/token/{created['id']}")).status_code == 404


async def test_an_unknown_token_is_refused(client: AsyncClient) -> None:
    response = await client.get("/preference", headers=_with("jp_pat_not-a-real-token"))
    assert response.status_code == 401


async def test_live_tokens_are_capped(signed_in: AsyncClient) -> None:
    for index in range(5):
        await _token(signed_in, f"token {index}")
    assert (await signed_in.post("/account/token", json={"name": "sixth"})).status_code == 409


async def test_another_accounts_token_sees_only_its_own_data(signed_in: AsyncClient) -> None:
    await signed_in.put("/preference", json=TARGETS)
    owner_token = (await _token(signed_in))["token"]

    other = await signed_in.post(
        "/account/signup",
        json={"name": "Other", "email": "other@example.com", "password": "correct-horse"},
    )
    other_session = _with(other.json()["accessToken"])
    other_token = (
        await signed_in.post("/account/token", json={"name": "o"}, headers=other_session)
    ).json()

    seen = (await signed_in.get("/preference", headers=_with(other_token["token"]))).json()
    assert seen["roles"] != TARGETS["roles"]

    revoke = await signed_in.delete(f"/account/token/{other_token['id']}")
    assert revoke.status_code == 404
    assert (await signed_in.get("/preference", headers=_with(owner_token))).status_code == 200
