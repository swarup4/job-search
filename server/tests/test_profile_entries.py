"""Education, certification and skill entries on My Details: added, replaced whole,
deleted, and never reachable from another account."""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

from tests.test_multi_account import sign_up


@dataclass(frozen=True)
class Kind:
    name: str
    listed_as: str
    full: dict
    replacement: dict
    incomplete: dict


EDUCATION = Kind(
    name="Education",
    listed_as="education",
    full={
        "degree": "B.Tech",
        "institution": "IIT Bombay",
        "location": "Mumbai",
        "start": "2012",
        "end": "2016",
    },
    replacement={"degree": "M.Tech", "institution": "IISc"},
    incomplete={"degree": "B.Tech"},
)

CERTIFICATION = Kind(
    name="Certification",
    listed_as="certification",
    full={"name": "CKA", "issuer": "CNCF", "year": "2023"},
    replacement={"name": "AWS SAA", "issuer": "Amazon"},
    incomplete={"name": "CKA"},
)

KINDS = pytest.mark.parametrize("kind", [EDUCATION, CERTIFICATION], ids=lambda kind: kind.name)


async def _add(client: AsyncClient, kind: Kind, headers: dict[str, str] | None = None) -> dict:
    response = await client.post(f"/profile/add{kind.name}", json=kind.full, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def _listed(client: AsyncClient, kind: Kind, headers: dict[str, str] | None = None) -> list:
    return (await client.get("/profile/getProfile", headers=headers)).json()[kind.listed_as]


# --- add ---------------------------------------------------------------------


@KINDS
async def test_an_added_entry_is_listed_on_the_profile(signed_in: AsyncClient, kind: Kind) -> None:
    created = await _add(signed_in, kind)
    assert {key: created[key] for key in kind.full} == kind.full

    listed = await _listed(signed_in, kind)
    assert [entry["id"] for entry in listed] == [created["id"]]


@KINDS
async def test_add_needs_a_token(client: AsyncClient, kind: Kind) -> None:
    assert (await client.post(f"/profile/add{kind.name}", json=kind.full)).status_code == 401


@KINDS
async def test_add_rejects_a_missing_required_field(signed_in: AsyncClient, kind: Kind) -> None:
    response = await signed_in.post(f"/profile/add{kind.name}", json=kind.incomplete)
    assert response.status_code == 422
    assert await _listed(signed_in, kind) == []


# --- update ------------------------------------------------------------------


@KINDS
async def test_update_replaces_the_whole_entry(signed_in: AsyncClient, kind: Kind) -> None:
    created = await _add(signed_in, kind)

    response = await signed_in.put(
        f"/profile/update{kind.name}/{created['id']}", json=kind.replacement
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["id"] == created["id"]

    # A PUT, not a PATCH: optional fields left out of the body are cleared.
    for key in kind.full:
        assert updated[key] == kind.replacement.get(key)

    listed = await _listed(signed_in, kind)
    assert [{key: entry[key] for key in kind.full} for entry in listed] == [
        {key: kind.replacement.get(key) for key in kind.full}
    ]


@KINDS
async def test_update_of_an_unknown_entry_is_a_404(signed_in: AsyncClient, kind: Kind) -> None:
    response = await signed_in.put(
        f"/profile/update{kind.name}/{PydanticObjectId()}", json=kind.replacement
    )
    assert response.status_code == 404


@KINDS
async def test_update_rejects_a_bad_id_and_a_bad_body(signed_in: AsyncClient, kind: Kind) -> None:
    created = await _add(signed_in, kind)

    assert (
        await signed_in.put(f"/profile/update{kind.name}/not-an-id", json=kind.replacement)
    ).status_code == 422
    assert (
        await signed_in.put(f"/profile/update{kind.name}/{created['id']}", json=kind.incomplete)
    ).status_code == 422


@KINDS
async def test_update_needs_a_token(client: AsyncClient, kind: Kind) -> None:
    response = await client.put(
        f"/profile/update{kind.name}/{PydanticObjectId()}", json=kind.replacement
    )
    assert response.status_code == 401


@KINDS
async def test_another_account_cannot_update_an_entry(client: AsyncClient, kind: Kind) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    created = await _add(client, kind, one)

    response = await client.put(
        f"/profile/update{kind.name}/{created['id']}", json=kind.replacement, headers=two
    )
    assert response.status_code == 404

    listed = await _listed(client, kind, one)
    assert {key: listed[0][key] for key in kind.full} == kind.full
    assert await _listed(client, kind, two) == []


# --- delete ------------------------------------------------------------------


@KINDS
async def test_delete_removes_the_entry(signed_in: AsyncClient, kind: Kind) -> None:
    created = await _add(signed_in, kind)

    response = await signed_in.delete(f"/profile/delete{kind.name}/{created['id']}")
    assert response.status_code == 204
    assert await _listed(signed_in, kind) == []

    again = await signed_in.delete(f"/profile/delete{kind.name}/{created['id']}")
    assert again.status_code == 404


@KINDS
async def test_delete_rejects_a_bad_id(signed_in: AsyncClient, kind: Kind) -> None:
    assert (await signed_in.delete(f"/profile/delete{kind.name}/not-an-id")).status_code == 422


@KINDS
async def test_delete_needs_a_token(client: AsyncClient, kind: Kind) -> None:
    response = await client.delete(f"/profile/delete{kind.name}/{PydanticObjectId()}")
    assert response.status_code == 401


@KINDS
async def test_another_account_cannot_delete_an_entry(client: AsyncClient, kind: Kind) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    created = await _add(client, kind, one)

    response = await client.delete(f"/profile/delete{kind.name}/{created['id']}", headers=two)
    assert response.status_code == 404
    assert [entry["id"] for entry in await _listed(client, kind, one)] == [created["id"]]


# --- updateSkill -------------------------------------------------------------

SKILL = {"name": "Languages", "items": ["Python", "Go"]}


async def _add_skill(client: AsyncClient, headers: dict[str, str] | None = None) -> dict:
    response = await client.post("/profile/addSkill", json=SKILL, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_update_skill_replaces_the_group(signed_in: AsyncClient) -> None:
    created = await _add_skill(signed_in)

    response = await signed_in.put(
        f"/profile/updateSkill/{created['id']}", json={"name": "Programming"}
    )
    assert response.status_code == 200, response.text
    # `items` was left out of a full replace, so it falls back to empty.
    assert (response.json()["name"], response.json()["items"]) == ("Programming", [])

    listed = (await signed_in.get("/profile/getProfile")).json()["skill"]
    assert [(entry["id"], entry["name"]) for entry in listed] == [(created["id"], "Programming")]


async def test_update_skill_of_an_unknown_group_is_a_404(signed_in: AsyncClient) -> None:
    response = await signed_in.put(f"/profile/updateSkill/{PydanticObjectId()}", json=SKILL)
    assert response.status_code == 404


async def test_update_skill_rejects_a_bad_body_and_a_bad_id(signed_in: AsyncClient) -> None:
    created = await _add_skill(signed_in)

    assert (
        await signed_in.put(f"/profile/updateSkill/{created['id']}", json={"items": ["Rust"]})
    ).status_code == 422
    assert (
        await signed_in.put(
            f"/profile/updateSkill/{created['id']}", json={"name": "x", "items": "Rust"}
        )
    ).status_code == 422
    assert (await signed_in.put("/profile/updateSkill/not-an-id", json=SKILL)).status_code == 422


async def test_update_skill_needs_a_token(client: AsyncClient) -> None:
    response = await client.put(f"/profile/updateSkill/{PydanticObjectId()}", json=SKILL)
    assert response.status_code == 401


async def test_another_account_cannot_update_a_skill_group(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    created = await _add_skill(client, one)

    response = await client.put(
        f"/profile/updateSkill/{created['id']}", json={"name": "Hijacked"}, headers=two
    )
    assert response.status_code == 404

    listed = (await client.get("/profile/getProfile", headers=one)).json()["skill"]
    assert (listed[0]["name"], listed[0]["items"]) == (SKILL["name"], SKILL["items"])
