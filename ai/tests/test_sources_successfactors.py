"""The SuccessFactors adapter, over its search page's markup recorded on 2026-12-27."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from sources import successfactors
from sources.base import Filters, Harvest
from sources.detect import detect
from sources.http import Fetcher
from sources.search import PAGES_PER_WORKDAY_PAGE

HOST = "careers.acme.com"
FILTERS = Filters(
    titles=["AI"], locations=["Pune", "India"], countries=["India"], workdayMaxPages=1
)
Row = tuple[str, str]


def results(rows: list[Row]) -> str:
    if not rows:
        return '<div id="noresults">None</div>'
    body = "".join(
        f'<tr class="data-row"><td><a class="jobTitle-link" href="{path}">{title}</a>'
        f'<a class="jobTitle-link" href="{path}">{title}</a></td></tr>'
        for path, title in rows
    )
    return f'<table id="searchresults">{body}</table>'


def job(title: str, place: str = "Pune, IN", text: str = "Build things.") -> str:
    return (
        f'<span itemprop="title">{title}</span><meta itemprop="streetAddress" content="{place}">'
        f'<span itemprop="description">{text}</span>'
    )


def site(
    search: Callable[[httpx.QueryParams], list[Row]], pages: dict[str, str], seen: list[httpx.URL]
) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        seen.append(request.url)
        if request.url.path == "/search/":
            return httpx.Response(200, text=results(search(request.url.params)))
        page = pages.get(request.url.path)
        return httpx.Response(404) if page is None else httpx.Response(200, text=page)

    return httpx.MockTransport(handle)


async def pull(
    search: Callable[[httpx.QueryParams], list[Row]],
    pages: dict[str, str],
    filters: Filters = FILTERS,
    stored: str = "",
    limit: int | None = None,
) -> tuple[Harvest, list[httpx.URL]]:
    seen: list[httpx.URL] = []

    async def is_stored(url: str) -> bool:
        return url == stored

    async with Fetcher(transport=site(search, pages, seen)) as http:
        source = {"name": "Acme", "config": {"host": HOST}}
        return await successfactors.fetch(source, http, is_stored, filters, limit), seen


async def test_searches_by_title_and_country_and_reads_only_what_matches() -> None:
    rows = [("/job/Pune-AI-Lead/11/", "AI &amp; Data Lead"), ("/job/Pune-Aide/12/", "Aide")]
    harvest, seen = await pull(lambda _: rows, {"/job/Pune-AI-Lead/11/": job("AI &amp; Data Lead")})
    assert (seen[0].params["title"], seen[0].params["locationsearch"]) == ("AI", "India")
    assert len(seen) == 2
    [posting] = harvest.postings
    assert (posting.refId, posting.title, posting.country) == ("11", "AI & Data Lead", "India")
    assert posting.listingUrl == f"https://{HOST}/job/Pune-AI-Lead/11/"
    assert harvest.fetched == 2 and harvest.otherTitles == ["Aide"]


async def test_reads_every_page_of_a_search_up_to_the_cap() -> None:
    everything = [(f"/job/x/{n}/", "Clerk") for n in range(400)]

    def search(query: httpx.QueryParams) -> list[Row]:
        start = int(query["startrow"])
        return everything[start : start + 25]

    harvest, seen = await pull(search, {})
    assert harvest.fetched == 100 and len(seen) == PAGES_PER_WORKDAY_PAGE
    del everything[30:]
    assert (await pull(search, {}))[0].fetched == 30


async def test_a_skill_counts_only_when_the_description_names_it() -> None:
    def search(query: httpx.QueryParams) -> list[Row]:
        if query["q"] != '"RAG"':
            return []
        return [("/job/a/1/", "Developer"), ("/job/b/2/", "Tester")]

    pages = {"/job/a/1/": job("Developer", text="RAG systems"), "/job/b/2/": job("Tester")}
    harvest, _ = await pull(search, pages, FILTERS.model_copy(update={"skills": ["RAG"]}))
    assert [posting.title for posting in harvest.postings] == ["Developer"]
    assert harvest.bySkill == 1


async def test_stored_limited_foreign_and_broken_postings() -> None:
    rows = [(f"/job/x/{n}/", "AI Engineer") for n in range(1, 5)]
    pages = {
        "/job/x/2/": job("AI Engineer", place="Austin, TX, US"),
        "/job/x/4/": job("AI Engineer"),
    }
    first = f"https://{HOST}/job/x/1/"
    harvest, _ = await pull(lambda _: rows, pages, stored=first)
    assert (harvest.known, harvest.failed) == (1, 1)
    assert [posting.refId for posting in harvest.postings] == ["4"]
    _, seen = await pull(lambda _: rows, pages, stored=first, limit=1)
    assert [url.path for url in seen] == ["/search/", "/job/x/2/"]


async def test_a_page_that_is_not_its_search_is_an_error() -> None:
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404 if request.url.path == "/robots.txt" else 200, text="<p>Hi</p>")

    async def is_stored(url: str) -> bool:
        return False

    source = {"name": "Acme", "config": {"host": HOST}}
    async with Fetcher(transport=httpx.MockTransport(handle)) as http:
        with pytest.raises(ValueError, match="search page"):
            await successfactors.fetch(source, http, is_stored, FILTERS)


async def test_detection_recognises_the_search_page() -> None:
    transport = site(lambda _: [("/job/x/1/", "Clerk")], {"/careers": "<p>Join us</p>"}, [])
    async with Fetcher(transport=transport) as http:
        found = await detect(f"https://{HOST}/careers", http)
    assert (found.platform, found.config) == ("successfactors", {"host": HOST})
