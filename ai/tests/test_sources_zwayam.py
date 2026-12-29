"""The Zwayam adapter, over the shapes its search answered with on 2026-12-28."""

from __future__ import annotations

import asyncio
import json
import re
from base64 import b64encode
from typing import Any

import httpx
import pytest

from sources import zwayam
from sources.base import Filters, Harvest
from sources.detect import detect
from sources.http import Fetcher, RobotsDisallowed

HOST = "careers.acme.com"
INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
PAGE = (
    '<base href="/acme/"><script src="polyfills.1.js"></script><script src="main.a1.js"></script>'
)
PUNE = {"country": "India", "formattedLocation": "Pune, Maharashtra, India"}


@pytest.fixture(autouse=True)
def no_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(zwayam, "PAUSE", 0.0)


def job(number: int, title: str = "AI Engineer", **over: Any) -> dict[str, Any]:
    return {
        "id": number,
        "jobCode": f"C{number}",
        "jobTitle": title,
        "location": "PUNE",
        "jobLocationRecord": [PUNE],
        "createdDate": 1795680522000,
        "jobUrl": f"ai-engineer-{number}",
        "mediumDescription": "<p>Build thi",
        "longDescription": "<p>Build things.</p>",
        **over,
    }


def site(
    jobs: list[dict[str, Any]], seen: list[str], robots: str = "", company: str = "15173"
) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.path == "/robots.txt":
            text = robots if url.host == HOST else ""
            return httpx.Response(200, text=text) if text else httpx.Response(404)
        seen.append(str(url))
        if url.host == HOST:
            text = f'x={{COMPANYID:"{b64encode(company.encode()).decode()}"}}'
            return httpx.Response(200, text=text if url.path == "/acme/main.a1.js" else PAGE)
        if str(url) == zwayam.DETAIL:
            asked = json.loads(request.content)
            assert asked["companyId"] == company
            [found] = [row for row in jobs if row["jobUrl"] == asked["jobUrl"]][:1]
            return httpx.Response(200 if found["longDescription"] != "down" else 500, json=found)
        fields = dict(re.findall(r'name="(\w+)"\r\n\r\n(.*?)\r\n', request.content.decode()))
        if (fields["companyId"], fields["domain"]) != ("MTUxNzM=", HOST):
            return httpx.Response(200, json={"code": 200, "data": None})
        start = json.loads(fields["filterCri"])["paginationStartNo"]
        rows = [{"_source": row} for row in jobs[start : start + 2]]
        return httpx.Response(200, json={"data": {"data": rows, "totalCount": len(jobs)}})

    return httpx.MockTransport(handle)


async def pull(
    jobs: list[dict[str, Any]],
    company: str = "15173",
    robots: str = "",
    filters: Filters = INDIA,
) -> tuple[Harvest, list[str]]:
    seen: list[str] = []

    async def is_stored(url: str) -> bool:
        return False

    async with Fetcher(transport=site(jobs, seen, robots)) as http:
        source = {"name": "Acme", "config": {"host": HOST, "company": company}}
        return await zwayam.fetch(source, http, is_stored, filters), seen


async def test_maps_a_posting() -> None:
    harvest, _ = await pull([job(1)])
    [posting] = harvest.postings
    assert (posting.refId, posting.title, posting.company) == ("C1", "AI Engineer", "Acme")
    assert (posting.location, posting.country) == ("Pune, Maharashtra, India", "India")
    assert posting.listingUrl == f"https://{HOST}/acme/jobview/ai-engineer-1"
    assert posting.postedAt is not None and posting.postedAt.date().isoformat() == "2026-11-26"
    assert posting.html == "<p>Build things.</p>"


async def test_reads_every_page_and_a_job_seen_twice_once() -> None:
    harvest, seen = await pull([job(1), job(2), job(2), job(3), job(4, "Clerk")])
    assert [posting.refId for posting in harvest.postings] == ["C1", "C2", "C3"]
    assert (harvest.fetched, harvest.otherTitles) == (4, ["Clerk"])
    assert seen.count(zwayam.API) == 3


@pytest.mark.parametrize(
    ("over", "country"),
    [
        ({"location": "Hyderabad, Telangāna, India", "jobLocationRecord": []}, "India"),
        ({"location": "Tokyo, Japan", "jobLocationRecord": None}, "left out"),
        ({"location": "Cincinnati Ohio 45227", "jobLocationRecord": []}, "left out"),
        (
            {
                "jobLocationRecord": [
                    PUNE,
                    {"country": "Japan", "formattedLocation": "Tokyo, Japan"},
                ]
            },
            None,
        ),
    ],
)
async def test_reads_the_place(over: dict[str, Any], country: str | None) -> None:
    harvest, _ = await pull([job(1, **over)])
    assert harvest.failed == 0
    assert [p.country for p in harvest.postings] == ([] if country == "left out" else [country])


async def test_the_cut_off_preview_is_never_kept() -> None:
    harvest, _ = await pull([job(1, longDescription=None), job(2, longDescription="down"), job(3)])
    assert harvest.failed == 2
    assert [posting.html for posting in harvest.postings] == ["<p>Build things.</p>"]


async def test_both_halves_of_a_description_are_kept() -> None:
    harvest, _ = await pull([job(1, role="<p>Lead people.</p>")])
    assert harvest.postings[0].html == "<p>Build things.</p>\n<p>Lead people.</p>"


async def test_a_skill_is_read_from_the_list_and_only_wanted_jobs_are_opened() -> None:
    skilled = job(1, "Developer", parsed_skills=["LangChain"])
    filters = INDIA.model_copy(update={"skills": ["LangChain"]})
    harvest, seen = await pull([skilled, job(2, "Clerk")], filters=filters)
    assert ([p.title for p in harvest.postings], harvest.bySkill) == (["Developer"], 1)
    assert seen.count(zwayam.DETAIL) == 1


async def test_full_texts_are_asked_for_one_at_a_time_across_companies() -> None:
    running = most = 0

    async def handle(request: httpx.Request) -> httpx.Response:
        nonlocal running, most
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        running += 1
        most = max(most, running)
        await asyncio.sleep(0)
        running -= 1
        return httpx.Response(200, json={})

    async with Fetcher(transport=httpx.MockTransport(handle)) as http:
        await asyncio.gather(*(http.post_json_slowly(zwayam.DETAIL, {}, 0.0) for _ in range(6)))
    assert most == 1


async def test_an_unknown_company_is_an_error() -> None:
    with pytest.raises(ValueError, match="no board"):
        await pull([job(1)], company="1")


async def test_a_site_that_refuses_crawlers_is_not_read_through_zwayam() -> None:
    with pytest.raises(RobotsDisallowed):
        await pull([job(1)], robots="User-agent: *\nDisallow: /")


@pytest.mark.parametrize(("company", "found"), [("15173", "zwayam"), ("not a number", None)])
async def test_the_company_number_comes_from_the_sites_script(
    company: str, found: str | None
) -> None:
    async with Fetcher(transport=site([], [], company=company)) as http:
        detected = await detect(f"https://{HOST}/", http)
    assert detected.platform == found
    if found:
        assert detected.config == {"host": HOST, "company": "15173"}
