"""The sitemap adapter, against the shapes five sites answered with on 2026-12-27."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from sources import sitemap
from sources.base import Filters, Harvest
from sources.detect import detect
from sources.http import Fetcher

HOST = "careers.acme.com"
INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)
PUNE = {
    "address": {"addressLocality": "Pune", "addressRegion": "Maharashtra", "addressCountry": "IN"}
}


def listed(*jobs: tuple[str, str]) -> str:
    rows = "".join(
        f"<url><loc>{url if '://' in url else f'https://{HOST}{url}'}</loc>"
        f"<lastmod>{changed}</lastmod></url>"
        for url, changed in jobs
    )
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


def job(title: str = "AI Engineer", kind: str = "application/ld+json", **over: Any) -> str:
    data = {
        "@type": "JobPosting",
        "title": title,
        "description": "<p>Build things.</p>",
        "identifier": "R-1",
        "datePosted": "2026-12-22",
        "employmentType": "FULL_TIME",
        "jobLocation": PUNE,
        **over,
    }
    return f'<script id="x" type="{kind}">{json.dumps(data)}</script>'


async def pull(
    pages: dict[str, str], filters: Filters = INDIA, stored: str = "", limit: int | None = None
) -> tuple[Harvest, list[str]]:
    seen: list[str] = []

    async def is_stored(url: str) -> bool:
        return url == stored

    async with Fetcher(transport=site(pages, seen)) as http:
        source = {"name": "Acme", "config": {"host": HOST}}
        return await sitemap.fetch(source, http, is_stored, filters, limit), seen


def site(pages: dict[str, str], seen: list[str]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path != "/robots.txt":
            seen.append(f"{request.url.host}{request.url.path}")
        page = pages.get(request.url.path) if request.url.host == HOST else None
        return httpx.Response(404) if page is None else httpx.Response(200, text=page)

    return httpx.MockTransport(handle)


async def test_maps_a_posting() -> None:
    pages = {"/sitemap.xml": listed(("/jobs/12/ai-engineer/", "")), "/jobs/12/ai-engineer/": job()}
    [posting] = (await pull(pages))[0].postings
    assert (posting.refId, posting.title, posting.company) == ("R-1", "AI Engineer", "Acme")
    assert (posting.location, posting.country) == ("Pune, Maharashtra, India", "India")
    assert (posting.jobType, posting.listingUrl) == (
        "full_time",
        f"https://{HOST}/jobs/12/ai-engineer/",
    )
    assert posting.postedAt is not None and posting.postedAt.tzinfo is not None


@pytest.mark.parametrize(
    "page",
    [
        # Cognizant escapes the plus sign.
        job(kind="application/ld&#x2B;json"),
        # Wells Fargo lists the addresses of one place.
        job(jobLocation=[{"address": [{"addressLocality": "PUNE", "addressCountry": "India"}]}]),
        # Sopra Steria puts the country in the city, and lists the job type.
        job(
            jobLocation=[{"address": {"addressLocality": "Pune, India"}}],
            employmentType=["Standard"],
            identifier={"value": "u1"},
        ),
        # Bank of America, with a city where the second country should be.
        job(
            title="AI &amp; Data Engineer",
            jobLocation=[PUNE, {"address": {"addressLocality": "Gf", "addressCountry": "Mumbai"}}],
        ),
        "<script type='application/ld+json'>{broken</script>" + job(),
        job().replace("things.", "things.\n"),
    ],
)
async def test_reads_every_shape_seen(page: str) -> None:
    pages = {"/sitemap.xml": listed(("/jobs/12/ai-engineer/", "")), "/jobs/12/ai-engineer/": page}
    harvest, _ = await pull(pages)
    assert len(harvest.postings) == 1 and harvest.failed == 0


async def test_reads_only_pages_whose_address_could_match() -> None:
    pages = {
        "/sitemap.xml": listed(
            ("/jobs/1/aiml-architect/", ""), ("/jobs/2/maintenance-lead/", ""), ("/jobs/", "")
        ),
        "/jobs/1/aiml-architect/": job("AI/ML Architect"),
    }
    harvest, seen = await pull(pages)
    assert seen == [f"{HOST}/sitemap.xml", f"{HOST}/jobs/1/aiml-architect/"]
    assert harvest.fetched == 2 and harvest.otherTitles == ["maintenance lead"]
    assert [posting.title for posting in harvest.postings] == ["AI/ML Architect"]


async def test_an_address_with_only_a_code_is_read_for_its_title() -> None:
    harvest, _ = await pull(
        {
            "/sitemap.xml": listed(("/jobs/fk0zcnq/", "2026-12-22"), ("/jobs/fk0zgq4/", "")),
            "/jobs/fk0zcnq/": job(),
            "/jobs/fk0zgq4/": job("Nurse"),
        }
    )
    assert [posting.title for posting in harvest.postings] == ["AI Engineer"]
    assert harvest.otherTitles == ["Nurse"]


async def test_a_job_listed_in_several_languages_is_read_once() -> None:
    first = "/apj-en/jobs/7/ai-engineer/"
    pages = {
        "/sitemap.xml": listed(("/us-en/jobs/7/ai-engineer/", "2026-12-02"), (first, "2026-12-01")),
        first: job(),
    }
    harvest, _ = await pull(pages)
    assert harvest.fetched == 1
    assert [posting.listingUrl for posting in harvest.postings] == [f"https://{HOST}{first}"]


async def test_jobs_filed_under_a_city_stay_apart() -> None:
    paths = ["/job/pune/ai-engineer/27600/815", "/job/pune/ai-engineer/27600/816"]
    pages = {"/sitemap.xml": listed(*((path, "") for path in paths))}
    pages |= {path: job(identifier=None) for path in paths}
    harvest, _ = await pull(pages)
    assert sorted(posting.refId for posting in harvest.postings) == ["815", "816"]


async def test_follows_a_sitemap_index_but_never_to_another_host() -> None:
    elsewhere = "https://192.168.1.4"
    pages = {
        "/sitemap.xml": listed(("/jobs.xml", ""), (f"{elsewhere}/x.xml", "")),
        "/jobs.xml": listed(
            ("/job/ai-engineer-in-pune-jid-9", ""), (f"{elsewhere}/jobs/1/ai/", "")
        ),
        "/job/ai-engineer-in-pune-jid-9": job(),
    }
    harvest, seen = await pull(pages)
    assert len(harvest.postings) == 1
    assert all(address.startswith(HOST) for address in seen)


async def test_leaves_out_other_places_and_stored_jobs() -> None:
    abroad = {"address": {"addressLocality": "Austin", "addressCountry": "US"}}
    pages = {
        "/sitemap.xml": listed(("/jobs/1/ai-a/", ""), ("/jobs/2/ai-b/", ""), ("/jobs/3/ai-c/", "")),
        "/jobs/1/ai-a/": job(jobLocation=abroad),
        "/jobs/3/ai-c/": "<p>no data</p>",
    }
    harvest, seen = await pull(pages, stored=f"https://{HOST}/jobs/2/ai-b/")
    assert (harvest.known, harvest.failed, harvest.postings) == (1, 1, [])
    assert f"{HOST}/jobs/2/ai-b/" not in seen


async def test_a_limited_run_reads_the_newest_and_stops() -> None:
    paths = [f"/jobs/{n}/ai-{n}/" for n in range(10, 40)]
    pages = {"/sitemap.xml": listed(*((path, f"2026-12-{path[6:8]}") for path in paths))}
    pages |= {path: job() for path in paths}
    harvest, seen = await pull(pages, limit=2)
    assert len(harvest.postings) == 2
    assert harvest.postings[0].listingUrl.endswith("/jobs/39/ai-39/")
    assert len(seen) == 1 + sitemap.BATCH


@pytest.mark.parametrize("page", ["<html><br></html>", listed(("/about/", ""))])
async def test_a_site_without_a_job_sitemap_is_an_error(page: str) -> None:
    with pytest.raises(ValueError):
        await pull({"/sitemap.xml": page})


@pytest.mark.parametrize(("page", "platform"), [(job(), "sitemap"), ("<p>no data</p>", None)])
async def test_detection_needs_a_job_page_it_can_read(page: str, platform: str | None) -> None:
    pages = {
        "/careers": "<p>Join us</p>",
        "/sitemap.xml": listed(("/jobs/1/clerk/", "")),
        "/jobs/1/clerk/": page,
    }
    async with Fetcher(transport=site(pages, [])) as http:
        found = await detect(f"https://{HOST}/careers", http)
    assert found.platform == platform
    assert found.config == ({"host": HOST} if platform else {})
