"""Languages on the profile: saved with a level, replaced whole, read back with it."""

from __future__ import annotations

from httpx import AsyncClient

ENGLISH = {"name": "English", "level": "fluent"}
GERMAN = {"name": "German", "level": "conversational"}


async def test_languages_are_saved_and_read_back(signed_in: AsyncClient) -> None:
    created = await signed_in.post("/profile/createProfile", json={"languages": [ENGLISH]})
    assert created.status_code == 201, created.text

    profile = (await signed_in.get("/profile/getProfile")).json()["profile"]
    assert profile["languages"] == [ENGLISH]


async def test_an_update_replaces_the_whole_list(signed_in: AsyncClient) -> None:
    await signed_in.post("/profile/createProfile", json={"languages": [ENGLISH]})

    updated = await signed_in.patch("/profile/updateProfile", json={"languages": [GERMAN]})
    assert updated.status_code == 200, updated.text
    assert updated.json()["languages"] == [GERMAN]

    untouched = await signed_in.patch("/profile/updateProfile", json={"headline": "Engineer"})
    assert untouched.json()["languages"] == [GERMAN]


async def test_a_profile_starts_with_no_languages(signed_in: AsyncClient) -> None:
    created = await signed_in.post("/profile/createProfile", json={"headline": "Engineer"})
    assert created.json()["languages"] == []


async def test_an_unknown_level_is_refused(signed_in: AsyncClient) -> None:
    bad = {"languages": [{"name": "French", "level": "good"}]}
    assert (await signed_in.post("/profile/createProfile", json=bad)).status_code == 422
