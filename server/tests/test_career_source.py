"""The registry scraping reads from, and the result each run writes back."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from modules.career_source import service
from modules.career_source.models import CONFIG_KEYS, CareerSourceCreate, Platform
from seed_career_sources import SEED

ACCENTURE = {
    "name": "Accenture",
    "careersUrl": "https://accenture.wd103.myworkdayjobs.com/AccentureCareers",
    "platform": "workday",
    "config": {"tenant": "accenture", "wd": "wd103", "site": "AccentureCareers"},
}


async def test_requires_a_token(client: AsyncClient) -> None:
    response = await client.get("/career-source")
    assert response.status_code == 401


async def test_a_name_is_registered_once(signed_in: AsyncClient) -> None:
    first = await signed_in.post("/career-source", json=ACCENTURE)
    assert first.status_code == 201, first.text

    again = await signed_in.post("/career-source", json=ACCENTURE)
    assert again.status_code == 409


async def test_an_unknown_platform_is_refused(signed_in: AsyncClient) -> None:
    response = await signed_in.post("/career-source", json={**ACCENTURE, "platform": "taleo"})
    assert response.status_code == 422


async def test_list_filters_on_enabled(signed_in: AsyncClient) -> None:
    await signed_in.post("/career-source", json=ACCENTURE)
    await signed_in.post(
        "/career-source",
        json={**ACCENTURE, "name": "Zoom", "enabled": False, "notes": "robots.txt"},
    )

    enabled = (await signed_in.get("/career-source", params={"enabled": True})).json()
    assert [row["name"] for row in enabled] == ["Accenture"]

    everything = (await signed_in.get("/career-source")).json()
    assert [row["name"] for row in everything] == ["Accenture", "Zoom"]


async def test_a_run_result_is_recorded(signed_in: AsyncClient) -> None:
    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]

    response = await signed_in.put(
        f"/career-source/result/{source_id}",
        json={"fetched": 40, "matched": 6, "new": 5, "duplicate": 1},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["lastResult"]["new"] == 5
    assert body["lastResult"]["blocked"] is False
    assert body["lastRunAt"] is not None


async def test_patch_changes_only_what_it_sends(signed_in: AsyncClient) -> None:
    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]

    response = await signed_in.patch(f"/career-source/{source_id}", json={"enabled": False})
    body = response.json()
    assert body["enabled"] is False
    assert body["config"] == ACCENTURE["config"]


async def test_every_seeded_company_is_accepted() -> None:
    rows = [CareerSourceCreate(**row) for row in json.loads(SEED.read_text())]
    assert len({row.name for row in rows}) == len(rows)


OUTAGE = {"error": "HTTPStatusError: 302"}


async def record(signed_in: AsyncClient, source_id: str, result: dict[str, Any]) -> int:
    response = await signed_in.put(f"/career-source/result/{source_id}", json=result)
    assert response.status_code == 200, response.text
    return response.json()["failedRuns"]


async def test_failed_runs_are_counted_until_a_good_one(
    signed_in: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "SAME_TRY", timedelta(0))
    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]

    assert await record(signed_in, source_id, OUTAGE) == 1
    # Listings came back, but not one wanted posting could be read.
    assert await record(signed_in, source_id, {"fetched": 40, "failed": 6}) == 2
    [listed] = (await signed_in.get("/career-source")).json()
    assert listed["failedRuns"] == 2
    assert await record(signed_in, source_id, {"fetched": 40, "matched": 6, "failed": 1}) == 0


async def test_one_run_that_scrapes_a_company_again_counts_once(signed_in: AsyncClient) -> None:
    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]
    assert await record(signed_in, source_id, OUTAGE) == 1
    assert await record(signed_in, source_id, OUTAGE) == 1


@pytest.mark.parametrize(
    "result",
    [
        {"blocked": True, "error": "robots.txt disallows it"},
        {"fetched": 0},
        {"fetched": 40, "failed": 1},
        {"fetched": 9, "matched": 2, "failed": 1, "error": "one write was refused"},
    ],
)
async def test_these_results_are_not_a_failing_source(
    signed_in: AsyncClient, result: dict[str, Any]
) -> None:
    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]
    assert await record(signed_in, source_id, result) == 0


CAPTURE = {
    "name": "TCS",
    "careersUrl": "https://www.tcs.com/careers",
    "mode": "capture_only",
}


def test_every_platform_says_what_it_needs() -> None:
    assert set(CONFIG_KEYS) == set(Platform)


async def test_a_capture_only_company_is_listed_and_never_enabled(signed_in: AsyncClient) -> None:
    created = await signed_in.post("/career-source", json={**CAPTURE, "enabled": True})
    assert created.status_code == 201, created.text

    [listed] = (await signed_in.get("/career-source")).json()
    assert (listed["mode"], listed["platform"], listed["enabled"]) == ("capture_only", None, False)
    # The question both discovery paths ask.
    assert (await signed_in.get("/career-source", params={"enabled": True})).json() == []

    source_id = created.json()["id"]
    refused = await signed_in.patch(f"/career-source/{source_id}", json={"enabled": True})
    assert refused.status_code == 422
    assert "Capture only" in refused.json()["detail"]
    assert (await signed_in.get("/career-source")).json()[0]["enabled"] is False


async def test_a_company_moves_between_scraped_and_capture_only(signed_in: AsyncClient) -> None:
    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]
    path = f"/career-source/{source_id}"

    body = (await signed_in.patch(path, json={"mode": "capture_only"})).json()
    assert (body["mode"], body["enabled"]) == ("capture_only", False)
    # Its settings are kept, so it can go back.
    body = (await signed_in.patch(path, json={"mode": "scrape", "enabled": True})).json()
    assert (body["mode"], body["enabled"], body["config"]) == (
        "scrape",
        True,
        ACCENTURE["config"],
    )


@pytest.mark.parametrize(
    "change",
    [
        {"config": {"tenant": "accenture", "wd": "wd103"}},
        {"config": {"tenant": "accenture", "wd": "wd103", "site": "Careers", "board": "x"}},
        {"config": {"tenant": "evil.com/", "wd": "wd103", "site": "Careers"}},
        {"config": {"tenant": "accenture", "wd": "wd103", "site": ""}},
        {"platform": "oracle"},
        {"careersUrl": "javascript:alert(1)"},
    ],
)
async def test_unusable_settings_are_refused(
    signed_in: AsyncClient, change: dict[str, Any]
) -> None:
    created = await signed_in.post("/career-source", json={**ACCENTURE, **change})
    assert created.status_code == 422

    source_id = (await signed_in.post("/career-source", json=ACCENTURE)).json()["id"]
    edited = await signed_in.patch(f"/career-source/{source_id}", json=change)
    assert edited.status_code == 422
    assert isinstance(edited.json()["detail"], str)
    [kept] = (await signed_in.get("/career-source")).json()
    assert kept["config"] == ACCENTURE["config"]


async def test_each_mode_needs_its_own_fields(signed_in: AsyncClient) -> None:
    no_platform = {"name": "Acme", "careersUrl": "https://acme.com/careers"}
    assert (await signed_in.post("/career-source", json=no_platform)).status_code == 422
    no_address = {"name": "Acme", "mode": "capture_only"}
    assert (await signed_in.post("/career-source", json=no_address)).status_code == 422


# --- the open search directory ---------------------------------------------------

RUBRIK = {
    "name": "Rubrik",
    "platform": "greenhouse",
    "config": {"board": "rubrik"},
    "careersUrl": "https://boards.greenhouse.io/rubrik",
}
DIRECTORY = "/career-source/directory"


async def test_directory_companies_stay_off_the_company_list(signed_in: AsyncClient) -> None:
    await signed_in.post("/career-source", json=ACCENTURE)
    assert (await signed_in.post(DIRECTORY, json=[RUBRIK])).json() == {"added": 1}

    listed = (await signed_in.get("/career-source")).json()
    enabled = (await signed_in.get("/career-source", params={"enabled": True})).json()
    assert [row["name"] for row in listed] == [row["name"] for row in enabled] == ["Accenture"]
    assert [row["name"] for row in (await signed_in.get(DIRECTORY)).json()] == ["Rubrik"]


async def test_a_company_already_known_is_not_added_again(signed_in: AsyncClient) -> None:
    await signed_in.post("/career-source", json=ACCENTURE)
    other_site = {**ACCENTURE, "name": "ACN", "config": {**ACCENTURE["config"], "site": "Campus"}}
    same_name = {**RUBRIK, "name": "accenture"}
    again = {**RUBRIK, "name": "Rubrik Inc", "config": {"board": "RUBRIK"}}

    added = await signed_in.post(DIRECTORY, json=[other_site, same_name, RUBRIK, again])
    assert added.json() == {"added": 1}


async def test_a_capture_only_company_without_settings_does_not_break_it(
    signed_in: AsyncClient,
) -> None:
    await signed_in.post("/career-source", json={**CAPTURE, "platform": "workday"})
    assert (await signed_in.post(DIRECTORY, json=[RUBRIK])).json() == {"added": 1}


async def test_a_hidden_company_stays_hidden(signed_in: AsyncClient) -> None:
    await signed_in.post(DIRECTORY, json=[RUBRIK])
    found = (await signed_in.get("/career-source/getByName", params={"name": "Rubrik"})).json()
    await signed_in.patch(f"/career-source/{found['id']}", json={"enabled": False})

    assert (await signed_in.post(DIRECTORY, json=[RUBRIK])).json() == {"added": 0}
    assert (await signed_in.get(DIRECTORY)).json() == []


async def test_a_directory_company_can_join_the_list(signed_in: AsyncClient) -> None:
    await signed_in.post(DIRECTORY, json=[RUBRIK])
    found = (await signed_in.get("/career-source/getByName", params={"name": "Rubrik"})).json()
    assert found["directory"] is True

    change = {"directory": False, "enabled": True}
    assert (await signed_in.patch(f"/career-source/{found['id']}", json=change)).status_code == 200
    assert [row["name"] for row in (await signed_in.get("/career-source")).json()] == ["Rubrik"]
    assert (await signed_in.get(DIRECTORY)).json() == []
    # A listed company never goes back.
    back = await signed_in.patch(f"/career-source/{found['id']}", json={"directory": True})
    assert back.status_code == 422


async def test_adding_by_hand_takes_over_the_directory_company(signed_in: AsyncClient) -> None:
    await signed_in.post(DIRECTORY, json=[RUBRIK])
    created = await signed_in.post("/career-source", json={**RUBRIK, "notes": "mine"})
    assert created.status_code == 201, created.text
    [listed] = (await signed_in.get("/career-source")).json()
    assert (listed["notes"], listed["directory"]) == ("mine", False)


async def test_the_directory_starts_with_the_longest_unsearched(signed_in: AsyncClient) -> None:
    others = [{**RUBRIK, "name": n, "config": {"board": n}} for n in ("a", "b", "c")]
    await signed_in.post(DIRECTORY, json=others)
    rows = {row["name"]: row["id"] for row in (await signed_in.get(DIRECTORY)).json()}
    await record(signed_in, rows["a"], {"fetched": 1})

    order = [row["name"] for row in (await signed_in.get(DIRECTORY)).json()]
    assert order == ["b", "c", "a"]
    assert len((await signed_in.get(DIRECTORY, params={"limit": 1})).json()) == 1
    # Open search does not count as a run of the company list.
    assert (await service.last_run_summary()).companies == 0


async def test_a_dead_board_is_given_up_on(
    signed_in: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "SAME_TRY", timedelta(0))
    await signed_in.post(DIRECTORY, json=[RUBRIK])
    [row] = (await signed_in.get(DIRECTORY)).json()
    for _ in range(service.GIVE_UP_AFTER):
        await record(signed_in, row["id"], OUTAGE)
    assert (await signed_in.get(DIRECTORY)).json() == []


async def test_a_job_says_open_search_found_it(signed_in: AsyncClient) -> None:
    job = {"title": "AI Engineer", "company": "Rubrik", "location": "Pune", "source": "career_page"}
    created = (await signed_in.post("/job/createJob", json={**job, "openSearch": True})).json()
    assert (await signed_in.get(f"/job/getJob/{created['id']}")).json()["openSearch"] is True
    hits = (await signed_in.post("/job/search", json={})).json()["jobs"]
    assert hits[0]["openSearch"] is True
