"""The Avature adapter, over the shapes Siemens and Tesco answered with on 2026-12-28."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import unquote

import httpx
import pytest

from sources import avature
from sources.base import Filters, Harvest
from sources.detect import detect
from sources.http import Fetcher

HOST = "jobs.acme.com"
HOME = f"https://{HOST}/en_US/externaljobs"
INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
PER_PAGE = 2


def row(number: int, title: str = "AI Engineer", place: str = "Pune, Maharashtra, India") -> str:
    return (
        f'<article class="article article--result"><h3><a href="{HOME}/JobDetail/{number}">\n'
        f' {title}\n</a></h3><span class="list-item-location">\n<span>{place}</span>\n</span>'
        "</article>"
    )


def field(value: str, label: str = "", kind: str = "") -> str:
    name = f'<div class="article__content__view__field__label"> {label} </div>' if label else ""
    return (
        f'<div class="article__content__view__field {kind}">{name}'
        f'<div class="article__content__view__field__value">{value}</div></div>'
    )


def job(
    places: str = "<li> Pune - Maharashtra - India </li>", mode: str = "Hybrid (Remote/Office)"
) -> str:
    return (
        '<meta property="og:title" content="AI Engineer">'
        + field("531", "Job ID")
        + field("08-Oct-2026", "Posted since")
        + field("Full-time", "Job type")
        + field(mode, "Work mode")
        + field(f"<ul>{places}</ul>", "Location(s)", "tf_locations")
        + field("<p>Build things with LangChain.</p>", kind="tf_replaceFieldVideoTokens")
    )


def site(rows: list[str], page: str, seen: list[str]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        path = unquote(request.url.raw_path.decode().partition("?")[0])
        if path == "/robots.txt":
            return httpx.Response(404)
        if path == "/":
            agency = f'<a href="https://{HOST}/en_US/agency/SearchJobs">'
            link = f'<a href="{HOME}/SearchJobs">'
            return httpx.Response(200, text=agency + link + link)
        seen.append(path)
        if "/JobDetail/" in path:
            return httpx.Response(200, text=page)
        start = int(request.url.params.get("folderOffset", 0))
        pages = "".join(
            f'<a href="{HOME}/SearchJobs/x/?folderRecordsPerPage=2&amp;folderOffset={offset}">'
            for offset in range(0, len(rows), PER_PAGE)
        )
        shown = "".join(rows[start : start + PER_PAGE]) or (
            '<article class="article--result jobs--not-found"><h3>There are no jobs</h3></article>'
        )
        form = '<input name="listFilterMode">'
        return httpx.Response(
            200, text=f'{form}{shown}<div class="list-controls__pagination">{pages}</div>'
        )

    return httpx.MockTransport(handle)


async def pull(
    rows: list[str], page: str | None = None, filters: Filters = INDIA
) -> tuple[Harvest, list[str]]:
    seen: list[str] = []

    async def is_stored(url: str) -> bool:
        return False

    async with Fetcher(transport=site(rows, page or job(), seen)) as http:
        source = {"name": "Acme", "config": {"host": HOST, "site": "externaljobs"}}
        return await avature.fetch(source, http, is_stored, filters), seen


async def test_reads_the_labelled_fields_of_a_page() -> None:
    harvest, seen = await pull([row(531)])
    [posting] = harvest.postings
    assert (posting.refId, posting.title, posting.company) == ("531", "AI Engineer", "Acme")
    assert (posting.location, posting.country) == ("Pune, Maharashtra, India", "India")
    assert (posting.jobType, posting.workMode) == ("full_time", "hybrid")
    assert posting.postedAt is not None and posting.postedAt.date().isoformat() == "2026-10-08"
    assert "Build things" in posting.html and "Posted since" not in posting.html
    assert seen[0] == '/externaljobs/SearchJobs/"AI" India'


async def test_reads_jobposting_data_when_the_page_has_it() -> None:
    data: dict[str, Any] = {
        "@type": "JobPosting",
        "title": "AI Lead",
        "description": "<p>Lead.</p>",
        "jobLocation": {"address": {"addressLocality": "Bengaluru", "addressCountry": "India"}},
    }
    page = f'<script type="application/ld+json">{json.dumps(data)}</script>{job()}'
    harvest, _ = await pull([row(7)], page)
    [posting] = harvest.postings
    assert (posting.refId, posting.title, posting.location) == ("7", "AI Lead", "Bengaluru, India")


async def test_follows_the_pages_the_site_offers() -> None:
    harvest, seen = await pull([row(n) for n in range(5)])
    assert (harvest.fetched, len(harvest.postings)) == (5, 5)
    assert sum("SearchJobs" in path for path in seen) == 3


async def test_a_place_in_the_list_saves_opening_the_job() -> None:
    rows = [row(1, place="Berlin, Germany"), row(2, place="Multiple Locations"), row(3, "Clerk")]
    harvest, seen = await pull(rows, job("<li>Pune - India</li><li>Tokyo - Japan</li>"))
    assert [path for path in seen if "JobDetail" in path] == ["/en_US/externaljobs/JobDetail/2"]
    [posting] = harvest.postings
    assert (posting.location, posting.country) == ("Pune, India; Tokyo, Japan", None)
    assert harvest.otherTitles == ["Clerk"]


async def test_several_places_outside_the_wanted_country_are_left_out() -> None:
    harvest, _ = await pull([row(1, place="Multiple Locations")], job("<li>Hue - Vietnam</li>"))
    assert (harvest.postings, harvest.failed) == ([], 0)


async def test_a_skill_counts_only_when_the_description_names_it() -> None:
    filters = INDIA.model_copy(update={"skills": ["LangChain", "Kafka"]})
    harvest, _ = await pull([row(1, "Developer")], filters=filters)
    assert harvest.bySkill == 1
    harvest, _ = await pull(
        [row(1, "Developer")], filters=INDIA.model_copy(update={"skills": ["Kafka"]})
    )
    assert harvest.postings == []


async def test_a_term_cannot_leave_the_search_path() -> None:
    _, seen = await pull([], filters=INDIA.model_copy(update={"titles": ['AI/ML "Lead"']}))
    assert seen == ['/externaljobs/SearchJobs/"AI ML Lead" India']


async def test_no_results_is_not_an_error_but_another_page_is() -> None:
    harvest, _ = await pull([])
    assert harvest.fetched == 0

    def moved(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404 if request.url.path == "/robots.txt" else 200, text="<p>Hi</p>")

    async with Fetcher(transport=httpx.MockTransport(moved)) as http:
        with pytest.raises(ValueError, match="no Avature search page"):
            await avature._search(http, f"https://{HOST}/externaljobs/SearchJobs/", 0)


async def test_a_page_without_a_description_is_counted_as_failed() -> None:
    page = re.sub("<p>.*?</p>", "", job())
    harvest, _ = await pull([row(1)], page)
    assert (harvest.postings, harvest.failed) == ([], 1)


@pytest.mark.parametrize(
    ("mode", "stored"),
    [("Office/Site only", "on_site"), ("Remote only", "remote"), ("Something else", None)],
)
def test_work_mode(mode: str, stored: str | None) -> None:
    assert avature.read(job(mode=mode), f"{HOME}/JobDetail/1", "Acme").workMode == stored


async def test_the_site_is_found_from_the_search_it_links_to_most() -> None:
    async with Fetcher(transport=site([row(1)], job(), [])) as http:
        found = await detect(f"https://{HOST}/", http)
    assert (found.platform, found.config) == ("avature", {"host": HOST, "site": "externaljobs"})
