"""The BeeSite adapter, over the shapes Mercedes-Benz answered with on 2026-12-28."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from sources import beesite
from sources.base import Filters, Harvest
from sources.http import Fetcher

INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
PUNE = {"Country": "390", "CountryName": "Indien", "CountryCode": "IN", "CityName": "Pune"}
ULM = {"Country": "329", "CountryName": "Deutschland", "CountryCode": "DE", "CityName": "Ulm"}


def job(number: int, position: str = "", **over: Any) -> dict[str, Any]:
    position = position or f"mer{number}"
    return {
        "ID": str(number),
        "PositionID": position,
        "PositionTitle": "AI Engineer",
        "PositionURI": f"https://jobs.acme.com/ai-engineer-{number}",
        "PositionLocation": [PUNE],
        "PositionSchedule": [{"Code": "12", "Name": "Full time"}],
        "PositionFormattedDescription": [
            {"Tasks": "<p>Build.</p>", "Qualifications": "<p>Python.</p>"}
        ],
        "PublicationStartDate": "2026-12-17",
        **over,
    }


async def pull(
    jobs: list[dict[str, Any]], filters: Filters = INDIA, number: str = "390"
) -> tuple[Harvest, list[dict[str, Any]]]:
    """`number` is what the board calls India."""
    asked: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        body = json.loads(request.content)
        asked.append(body)
        found = jobs
        for criterion in body["SearchCriteria"]:
            found = found if number in criterion["CriterionValue"] else []
        start = body["SearchParameters"]["FirstItem"] - 1
        items = [{"MatchedObjectDescriptor": row} for row in found[start : start + 100]]
        result = {"SearchResultItems": items, "SearchResultCountAll": len(found)}
        return httpx.Response(200, json={"SearchResult": result})

    async def is_stored(url: str) -> bool:
        return False

    async with Fetcher(transport=httpx.MockTransport(handle)) as http:
        source = {"name": "Acme", "config": {"host": "jobs.api.acme.com"}}
        return await beesite.fetch(source, http, is_stored, filters), asked


async def test_maps_a_posting() -> None:
    harvest, asked = await pull([job(7)])
    [posting] = harvest.postings
    assert (posting.refId, posting.title, posting.company) == ("MER7", "AI Engineer", "Acme")
    assert (posting.location, posting.country) == ("Pune, India", "India")
    assert (posting.jobType, posting.html) == ("full_time", "<p>Build.</p>\n<p>Python.</p>")
    assert posting.postedAt is not None and posting.postedAt.date().isoformat() == "2026-12-17"
    assert asked[0]["SearchCriteria"][0]["CriterionValue"] == ["390"]


async def test_a_job_in_three_languages_is_kept_once_and_always_the_same_one() -> None:
    copies = [job(12, "mer1"), job(9, "mer1"), job(11, "mer1")]
    for jobs in (copies, copies[::-1]):
        harvest, _ = await pull(jobs)
        assert [p.listingUrl for p in harvest.postings] == ["https://jobs.acme.com/ai-engineer-9"]


async def test_reads_every_page() -> None:
    harvest, asked = await pull([job(n) for n in range(1, 251)])
    assert harvest.fetched == 250
    assert [body["SearchParameters"]["FirstItem"] for body in asked] == [1, 101, 201]


async def test_reads_the_whole_board_when_the_number_finds_nothing() -> None:
    harvest, asked = await pull([job(1), job(2, PositionLocation=[ULM])], number="999")
    assert [p.refId for p in harvest.postings] == ["MER1"]
    assert [bool(body["SearchCriteria"]) for body in asked] == [True, False]


async def test_a_country_without_a_number_reads_the_whole_board() -> None:
    wanted = {"countries": ["India", "Germany"], "locations": ["India", "Germany"]}
    harvest, asked = await pull(
        [job(1), job(2, PositionLocation=[ULM, PUNE])], INDIA.model_copy(update=wanted)
    )
    assert [bool(body["SearchCriteria"]) for body in asked] == [False]
    both = harvest.postings[1]
    assert (both.location, both.country) == ("Ulm, Germany; Pune, India", None)


@pytest.mark.parametrize(
    ("name", "stored"),
    [("Full time (part time possible)", "full_time"), ("Part time", "part_time"), ("", None)],
)
async def test_job_type(name: str, stored: str | None) -> None:
    harvest, _ = await pull([job(1, PositionSchedule=[{"Code": "0", "Name": name}])])
    assert harvest.postings[0].jobType == stored


async def test_a_job_without_a_description_costs_only_that_job() -> None:
    harvest, _ = await pull([job(1, PositionFormattedDescription=[{}]), job(2)])
    assert ([p.refId for p in harvest.postings], harvest.failed) == (["MER2"], 1)
