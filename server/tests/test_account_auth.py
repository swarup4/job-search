"""Login, refresh and the account update: the ways in, and what a signed-in user may
change about themselves."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.account.security import (
    ACCESS,
    ALGORITHM,
    REFRESH,
    RUN_TTL,
    SECRET,
    create_token,
)
from tests.test_multi_account import sign_up

CREDENTIALS = {"email": "test@example.com", "password": "correct-horse"}


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _refresh_token(client: AsyncClient) -> str:
    response = await client.post("/account/login", json=CREDENTIALS)
    assert response.status_code == 200, response.text
    return response.json()["refreshToken"]


# --- login -------------------------------------------------------------------


async def test_login_returns_a_working_pair(signed_in: AsyncClient) -> None:
    response = await signed_in.post("/account/login", json=CREDENTIALS)
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["account"]["email"] == CREDENTIALS["email"]
    assert body["account"]["name"] == "Test User"
    assert "passwordHash" not in body["account"]

    me = await signed_in.get("/account/getAccount", headers=_bearer(body["accessToken"]))
    assert me.status_code == 200, me.text
    assert me.json()["id"] == body["account"]["id"]


async def test_login_needs_no_token(client: AsyncClient) -> None:
    await sign_up(client, "Solo")
    response = await client.post(
        "/account/login", json={"email": "solo@example.com", "password": "correct-horse"}
    )
    assert response.status_code == 200, response.text


async def test_the_email_is_matched_whatever_its_case(signed_in: AsyncClient) -> None:
    response = await signed_in.post(
        "/account/login", json={**CREDENTIALS, "email": "Test@Example.com"}
    )
    assert response.status_code == 200, response.text

    again = await signed_in.post(
        "/account/signup",
        json={"name": "Twin", "email": "TEST@example.com", "password": "correct-horse"},
    )
    assert again.status_code == 409, again.text


async def test_a_wrong_password_and_an_unknown_email_look_the_same(
    signed_in: AsyncClient,
) -> None:
    wrong = await signed_in.post("/account/login", json={**CREDENTIALS, "password": "wrong-horse"})
    unknown = await signed_in.post(
        "/account/login", json={**CREDENTIALS, "email": "nobody@example.com"}
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"]


async def test_login_rejects_a_malformed_body(client: AsyncClient) -> None:
    assert (
        await client.post("/account/login", json={"email": "not-an-email", "password": "x"})
    ).status_code == 422
    assert (
        await client.post("/account/login", json={"email": "test@example.com"})
    ).status_code == 422
    assert (await client.post("/account/login", json={})).status_code == 422


# --- refresh -----------------------------------------------------------------


async def test_refresh_trades_a_refresh_token_for_a_new_pair(signed_in: AsyncClient) -> None:
    token = await _refresh_token(signed_in)

    response = await signed_in.post("/account/refresh", json={"refreshToken": token})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["account"]["email"] == CREDENTIALS["email"]

    me = await signed_in.get("/account/getAccount", headers=_bearer(body["accessToken"]))
    assert me.status_code == 200, me.text

    again = await signed_in.post("/account/refresh", json={"refreshToken": body["refreshToken"]})
    assert again.status_code == 200, again.text


async def test_refresh_refuses_an_access_token(signed_in: AsyncClient) -> None:
    access = (await signed_in.post("/account/login", json=CREDENTIALS)).json()["accessToken"]
    response = await signed_in.post("/account/refresh", json={"refreshToken": access})
    assert response.status_code == 401


async def test_a_refresh_token_is_not_an_access_token(signed_in: AsyncClient) -> None:
    token = await _refresh_token(signed_in)
    assert (await signed_in.get("/account/getAccount", headers=_bearer(token))).status_code == 401


async def test_refresh_refuses_an_expired_token(signed_in: AsyncClient) -> None:
    account_id = (await signed_in.get("/account/getAccount")).json()["id"]
    expired = jwt.encode(
        {"sub": account_id, "kind": REFRESH, "exp": datetime.now(UTC) - timedelta(minutes=1)},
        SECRET,
        algorithm=ALGORITHM,
    )
    response = await signed_in.post("/account/refresh", json={"refreshToken": expired})
    assert response.status_code == 401


async def test_refresh_refuses_a_token_signed_with_another_key(signed_in: AsyncClient) -> None:
    account_id = (await signed_in.get("/account/getAccount")).json()["id"]
    forged = jwt.encode(
        {"sub": account_id, "kind": REFRESH, "exp": datetime.now(UTC) + timedelta(days=1)},
        "a-different-secret-that-is-also-long-enough-0123456789",
        algorithm=ALGORITHM,
    )
    response = await signed_in.post("/account/refresh", json={"refreshToken": forged})
    assert response.status_code == 401


async def test_refresh_refuses_garbage(client: AsyncClient) -> None:
    response = await client.post("/account/refresh", json={"refreshToken": "not.a.jwt"})
    assert response.status_code == 401


async def test_refresh_refuses_a_token_for_an_account_that_does_not_exist(
    client: AsyncClient,
) -> None:
    orphan = create_token(str(PydanticObjectId()), REFRESH)
    response = await client.post("/account/refresh", json={"refreshToken": orphan})
    assert response.status_code == 401


async def test_refresh_needs_a_token_in_the_body(client: AsyncClient) -> None:
    assert (await client.post("/account/refresh", json={})).status_code == 422


# --- updateAccount -----------------------------------------------------------


async def test_update_account_changes_what_it_is_sent(signed_in: AsyncClient) -> None:
    response = await signed_in.patch(
        "/account/updateAccount",
        json={"name": "Renamed", "role": "GenAI Engineer", "profilePicture": "https://x/p.png"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Renamed"
    assert response.json()["role"] == "GenAI Engineer"
    assert response.json()["profilePicture"] == "https://x/p.png"

    stored = (await signed_in.get("/account/getAccount")).json()
    assert (stored["name"], stored["role"]) == ("Renamed", "GenAI Engineer")


async def test_update_account_leaves_unsent_and_null_fields_alone(signed_in: AsyncClient) -> None:
    await signed_in.patch("/account/updateAccount", json={"role": "Engineer"})

    response = await signed_in.patch("/account/updateAccount", json={"name": "Only Name"})
    assert response.json()["role"] == "Engineer"

    # `exclude_none` in the service: null means "not sent", not "clear it".
    nulled = await signed_in.patch("/account/updateAccount", json={"role": None})
    assert nulled.json()["role"] == "Engineer"


async def test_update_account_cannot_change_the_email(signed_in: AsyncClient) -> None:
    response = await signed_in.patch(
        "/account/updateAccount", json={"email": "hijack@example.com", "name": "Still Me"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["email"] == CREDENTIALS["email"]
    assert (await signed_in.post("/account/login", json=CREDENTIALS)).status_code == 200


async def test_update_account_needs_a_token(client: AsyncClient) -> None:
    assert (await client.patch("/account/updateAccount", json={"name": "x"})).status_code == 401


async def test_update_account_rejects_a_wrong_type(signed_in: AsyncClient) -> None:
    response = await signed_in.patch("/account/updateAccount", json={"name": ["not", "a", "str"]})
    assert response.status_code == 422


async def test_update_account_touches_only_the_callers_account(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")

    await client.patch("/account/updateAccount", json={"name": "Changed"}, headers=two)

    assert (await client.get("/account/getAccount", headers=one)).json()["name"] == "One"
    assert (await client.get("/account/getAccount", headers=two)).json()["name"] == "Changed"


async def test_a_read_token_cannot_update_the_account(signed_in: AsyncClient) -> None:
    created = await signed_in.post("/account/token", json={"name": "reader"})
    response = await signed_in.patch(
        "/account/updateAccount", json={"name": "x"}, headers=_bearer(created.json()["token"])
    )
    assert response.status_code == 403


async def test_an_access_token_for_a_missing_account_is_a_404(client: AsyncClient) -> None:
    ghost = create_token(str(PydanticObjectId()), ACCESS)
    response = await client.patch(
        "/account/updateAccount", json={"name": "x"}, headers=_bearer(ghost)
    )
    assert response.status_code == 404


# --- run token -----------------------------------------------------------------


async def _run_token(client: AsyncClient) -> str:
    response = await client.post("/account/run-token")
    assert response.status_code == 201, response.text
    return response.json()["token"]


async def test_a_run_token_acts_as_its_account_and_outlives_the_access_token(
    signed_in: AsyncClient,
) -> None:
    token = await _run_token(signed_in)
    me = await signed_in.get("/account/getAccount", headers=_bearer(token))
    assert me.status_code == 200, me.text
    assert me.json()["email"] == CREDENTIALS["email"]

    expires = datetime.fromtimestamp(jwt.decode(token, SECRET, [ALGORITHM])["exp"], UTC)
    assert expires - datetime.now(UTC) > RUN_TTL - timedelta(minutes=1)


async def test_a_run_token_can_write(signed_in: AsyncClient) -> None:
    token = await _run_token(signed_in)
    response = await signed_in.patch(
        "/account/updateAccount", json={"name": "Run"}, headers=_bearer(token)
    )
    assert response.status_code == 200, response.text


async def test_a_run_token_cannot_mint_another(signed_in: AsyncClient) -> None:
    token = await _run_token(signed_in)
    response = await signed_in.post("/account/run-token", headers=_bearer(token))
    assert response.status_code == 401


async def test_a_run_token_cannot_manage_personal_tokens(signed_in: AsyncClient) -> None:
    token = await _run_token(signed_in)
    response = await signed_in.post("/account/token", json={"name": "x"}, headers=_bearer(token))
    assert response.status_code == 401


async def test_a_run_token_is_not_a_refresh_token(signed_in: AsyncClient) -> None:
    token = await _run_token(signed_in)
    response = await signed_in.post("/account/refresh", json={"refreshToken": token})
    assert response.status_code == 401


async def test_a_read_token_cannot_mint_a_run_token(signed_in: AsyncClient) -> None:
    created = await signed_in.post("/account/token", json={"name": "reader"})
    response = await signed_in.post("/account/run-token", headers=_bearer(created.json()["token"]))
    assert response.status_code == 403


async def test_a_run_token_needs_a_session(client: AsyncClient) -> None:
    assert (await client.post("/account/run-token")).status_code == 401
