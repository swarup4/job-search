"""Reading the platform from a careers address, or from the page behind it."""

from __future__ import annotations

import httpx
import pytest

from api.companies import service
from config.errors import Invalid
from sources.detect import Detection, detect, public_address
from sources.http import Fetcher

SITE = "https://acme.com/careers"
ORACLE = "https://eofe.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/BNY-Careers"


async def look(
    url: str, page: str = "", status: int = 200, robots: str | None = None
) -> tuple[Detection, list[str]]:
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots) if robots else httpx.Response(404)
        seen.append(str(request.url))
        return httpx.Response(status, text=page)

    async with Fetcher(transport=httpx.MockTransport(handle)) as http:
        return await detect(url, http), seen


@pytest.mark.parametrize(
    ("url", "platform", "config"),
    [
        (
            "https://acme.wd103.myworkdayjobs.com/en-US/Careers/job/Pune/Engineer_R1",
            "workday",
            {"tenant": "acme", "wd": "wd103", "site": "Careers"},
        ),
        (
            "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/jobs",
            "workday",
            {"tenant": "acme", "wd": "wd5", "site": "External"},
        ),
        (
            "https://acme.wd1.myworkdayjobs.com/en-us/lateral",
            "workday",
            {"tenant": "acme", "wd": "wd1", "site": "lateral"},
        ),
        ("https://job-boards.greenhouse.io/acme/jobs/12", "greenhouse", {"board": "acme"}),
        ("https://boards.greenhouse.io/embed/job_board?for=acme", "greenhouse", {"board": "acme"}),
        ("https://jobs.lever.co/acme/71ed?source=x", "lever", {"board": "acme"}),
    ],
)
async def test_a_boards_own_address_needs_no_page(
    url: str, platform: str, config: dict[str, str]
) -> None:
    found, seen = await look(url)
    assert (found.platform, found.config, found.reason) == (platform, config, None)
    assert seen == []


@pytest.mark.parametrize(
    "page",
    [
        '<a href="https://jobs.lever.co/acme">Jobs</a> <a href="https://jobs.lever.co/acme/1">One</a>',
        r'<script>{"url":"https:\/\/jobs.lever.co\/acme"}</script>',
        '<script src="https://api.lever.co/v0/postings/acme?mode=json"></script>',
    ],
)
async def test_a_branded_page_is_searched_for_its_board(page: str) -> None:
    found, seen = await look(SITE, page)
    assert (found.platform, found.config) == ("lever", {"board": "acme"})
    assert found.careersUrl == SITE
    assert seen == [SITE]


async def test_the_oracle_site_number_comes_from_the_page() -> None:
    found, _ = await look(ORACLE, '<link href="/x?siteNumber=CX_3001&amp;size=1">')
    assert found.platform == "oracle"
    assert found.config == {"host": "eofe.fa.us2.oraclecloud.com", "site": "CX_3001"}

    found, _ = await look(ORACLE, "<html></html>")
    assert found.platform is None and "site number" in (found.reason or "")


async def test_several_boards_are_named_not_picked_from() -> None:
    page = '<a href="https://jobs.lever.co/acme"> <a href="https://job-boards.greenhouse.io/acme-labs">'
    found, _ = await look(SITE, page)
    assert found.platform is None
    assert "lever (acme)" in (found.reason or "") and "greenhouse (acme-labs)" in (
        found.reason or ""
    )


async def test_a_page_with_no_board_says_so() -> None:
    found, _ = await look(SITE, "<h1>Work with us</h1>")
    assert found.platform is None and not found.blocked
    assert "No supported job board" in (found.reason or "")


async def test_a_board_that_refuses_crawlers_is_blocked() -> None:
    url = "https://zoom.wd5.myworkdayjobs.com/Zoom"
    found, _ = await look(url, robots="User-agent: *\nDisallow: /Zoom/")
    assert found.blocked and "Capture only" in (found.reason or "")


@pytest.mark.parametrize(("status", "blocked"), [(403, True), (404, False)])
async def test_only_a_refusal_suggests_capture_only(status: int, blocked: bool) -> None:
    found, _ = await look(SITE, status=status)
    assert found.platform is None
    assert found.blocked is blocked
    assert ("Capture only" in (found.reason or "")) is blocked


async def test_an_address_that_does_not_answer_is_not_called_a_refusal() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no such host", request=request)

    async with Fetcher(transport=httpx.MockTransport(fail)) as http:
        found = await detect(SITE, http)
    assert not found.blocked and "could not be reached" in (found.reason or "")


@pytest.mark.parametrize(
    "url",
    [
        "",
        "careers",
        "http://localhost:8000/api",
        "http://127.0.0.1:8001",
        "http://[::1]/",
        "http://192.168.1.4/jobs",
        "http://printer.local/",
        "file:///etc/passwd",
        "https://acme.com:port/",
    ],
)
async def test_only_a_public_page_is_fetched(url: str) -> None:
    assert public_address(url) is None
    with pytest.raises(Invalid):
        await service.detect(url)


def test_a_missing_scheme_is_added() -> None:
    assert public_address(" careers.acme.com/jobs ") == "https://careers.acme.com/jobs"
