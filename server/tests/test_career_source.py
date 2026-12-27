"""The registry scraping reads from, and the result each run writes back."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from modules.career_source import service
from modules.career_source.models import CareerSourceCreate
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
    wanted = {
        "workday": {"tenant", "wd", "site"},
        "greenhouse": {"board"},
        "lever": {"board"},
        "oracle": {"host", "site"},
    }
    assert all(set(row.config) == wanted[row.platform] for row in rows)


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
