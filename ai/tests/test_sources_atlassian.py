"""The Atlassian adapter, over the shapes its pages carried on 2026-12-28."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from sources import atlassian
from sources.base import Filters, Harvest
from sources.http import Fetcher

INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
BENGALURU = "Bengaluru - India -   Bengaluru,  560071 India"


def job(number: int, title: str = "AI Engineer", places: Any = (BENGALURU,)) -> dict[str, Any]:
    listed = list(places) if places is not None else None
    return {"id": str(number), "title": title, "locations": listed, "applyUrl": "https://x/"}


def node(kind: str, *content: Any, **over: Any) -> dict[str, Any]:
    return {"nodeType": kind, "data": {}, "content": list(content), **over}


def text(value: str, *marks: str) -> dict[str, Any]:
    return {"nodeType": "text", "value": value, "marks": [{"type": mark} for mark in marks]}


def body(*content: Any) -> dict[str, Any]:
    value = node("document", *content)
    return {"type": "bodyContent", "parameters": {"body": {"type": "json", "value": value}}}


NOTICE = body(node("paragraph", text("Applying is down today.")))
HEADING = {
    "type": "jobPostingSubheading",
    "parameters": {"type": {"type": "text", "value": "Full-Time"}},
}
TEXT = [
    body(node("paragraph", text("What you'll do", "bold"))),
    body(node("unordered-list", node("list-item", node("paragraph", text("R&D <fast>"))))),
]


def page(*parts: Any) -> str:
    data = json.dumps({"slots": {"content": list(parts)}})
    return f"<script>window.a=1; window._uniformPreloadedComposition={data}; window.b=2</script>"


async def pull(
    jobs: list[dict[str, Any]], detail: str | None = None, filters: Filters = INDIA
) -> tuple[Harvest, list[str]]:
    opened: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if str(request.url) == atlassian.JOBS:
            return httpx.Response(200, text=page(*({"fields": row} for row in jobs)))
        opened.append(request.url.path.rpartition("/")[2])
        return httpx.Response(200, text=detail or page(NOTICE, HEADING, *TEXT))

    async def is_stored(url: str) -> bool:
        return False

    async with Fetcher(transport=httpx.MockTransport(handle)) as http:
        source = {"name": "Atlassian", "config": {}}
        return await atlassian.fetch(source, http, is_stored, filters), opened


async def test_maps_a_posting() -> None:
    harvest, _ = await pull([job(7)])
    [posting] = harvest.postings
    assert (posting.refId, posting.title, posting.company) == ("7", "AI Engineer", "Atlassian")
    assert (posting.location, posting.country) == ("Bengaluru, India", "India")
    assert (posting.jobType, posting.workMode) == ("full_time", None)
    assert posting.listingUrl == "https://www.atlassian.com/company/careers/details/7"


async def test_the_text_keeps_its_shape_and_leaves_out_the_notice() -> None:
    harvest, _ = await pull([job(7)])
    assert harvest.postings[0].html == (
        "<p><b>What you&#x27;ll do</b></p>\n<ul><li><p>R&amp;D &lt;fast&gt;</p></li></ul>"
    )


@pytest.mark.parametrize(
    ("places", "location", "country", "mode"),
    [
        (["Remote - Remote", BENGALURU], "Bengaluru, India", "India", None),
        (["Remote - India - Remote", "Remote - Remote"], "Remote, India", "India", "remote"),
        ([BENGALURU, "Remote - UK - Remote"], "Bengaluru, India; Remote, UK", None, None),
    ],
)
async def test_places(places: list[str], location: str, country: str | None, mode: str) -> None:
    [posting] = (await pull([job(1, places=places)]))[0].postings
    assert (posting.location, posting.country, posting.workMode) == (location, country, mode)


async def test_only_wanted_jobs_are_opened() -> None:
    elsewhere = job(2, places=["Sydney - Australia -   Sydney,  2000 Australia"])
    unplaced = [job(3, places=None), job(4, places=["Remote - Remote"])]
    harvest, opened = await pull([job(1), elsewhere, *unplaced, job(5, "Recruiter")])
    assert (opened, harvest.fetched, harvest.failed) == (["1"], 5, 0)
    assert harvest.otherTitles == ["Recruiter"]


async def test_a_page_without_text_is_counted_as_failed() -> None:
    harvest, _ = await pull([job(1)], page(NOTICE, HEADING))
    assert (harvest.postings, harvest.failed) == ([], 1)


async def test_a_list_without_jobs_is_an_error() -> None:
    with pytest.raises(ValueError, match="lists no jobs"):
        await pull([])
