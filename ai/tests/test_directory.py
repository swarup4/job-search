"""Open search: reading Common Crawl's index, which companies are worth searching, and
what a run with the switch on does."""

from __future__ import annotations

import gzip
import json
from typing import Any

import httpx
import pytest

from api.discovery import service as discovery
from api.discovery.models import DiscoveryRun
from mcp_servers.jobpilot_api.client import JobPilotApiError
from sources import commoncrawl, directory, workday
from sources.base import Filters
from sources.http import Fetcher

INDIA = Filters(titles=["AI"], locations=["India"], countries=["India"], workdayMaxPages=1)


# --- Common Crawl ----------------------------------------------------------------


def crawl(addresses: list[tuple[str, str]], per_block: int = 3) -> httpx.MockTransport:
    """An index holding these (sort key, address) pairs, served by byte range as theirs is."""
    lines = [f"{key} 2026 {json.dumps({'url': url})}" for key, url in sorted(addresses)]
    data, index = b"", ""
    for start in range(0, len(lines), per_block):
        block = gzip.compress("\n".join(lines[start : start + per_block]).encode())
        first = lines[start].partition(" ")[0]
        index += f"{first} 2026\tcdx-0.gz\t{len(data)}\t{len(block)}\t1\n"
        data += block
    files = {"cluster.idx": index.encode(), "cdx-0.gz": data}

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/collinfo.json":
            return httpx.Response(200, json=[{"id": "NEW"}, {"id": "OLD"}])
        assert "/NEW/" in request.url.path
        body = files[request.url.path.rpartition("/")[2]]
        first, last = map(int, request.headers["Range"].removeprefix("bytes=").split("-"))
        part = body[first : last + 1]
        headers = {"Content-Range": f"bytes {first}-{last}/{len(body)}"}
        return httpx.Response(206, content=part, headers=headers)

    return httpx.MockTransport(answer)


def filler(host: str, count: int) -> list[tuple[str, str]]:
    return [(f"{host})/{n:05}", f"https://{host}.test/{n}") for n in range(count)]


@pytest.mark.parametrize("around", [0, 1200])
async def test_every_board_in_the_index_is_found_once(around: int) -> None:
    """With `around` the index is larger than one read, so the search has to find its place."""
    transport = crawl(
        [
            *filler("aa,first", around),
            ("com,myworkdayjobs,wd3,rollsroyce)/a", "https://rollsroyce.wd3.myworkdayjobs.com/en-US/professional/job/x"),
            ("com,myworkdayjobs,wd3,rollsroyce)/b", "https://rollsroyce.wd3.myworkdayjobs.com/es/Professional"),
            ("com,myworkdayjobs,wd3,rollsroyce)/c", "https://rollsroyce.wd3.myworkdayjobs.com/robots.txt"),
            ("com,myworkdayjobs,wd3,rollsroyce)/d", "https://rollsroyce.wd3.myworkdayjobs.com/graduates"),
            *filler("ee,middle", around),
            ("io,greenhouse,boards)/druva", "https://boards.greenhouse.io/druva/jobs/1"),
            ("io,greenhouse,boards)/embed", "https://boards.greenhouse.io/embed/job_board?for=groww"),
            ("io,greenhouse,job-boards)/druva", "https://job-boards.greenhouse.io/druva"),
            *filler("zz,last", around),
        ]
    )  # fmt: skip
    found = await commoncrawl.boards(transport)
    names = sorted(str(list(board["config"].values())[-1]).lower() for board in found)
    assert names == ["druva", "graduates", "groww", "professional"]


async def test_a_server_that_ignores_the_range_is_refused() -> None:
    def whole(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/collinfo.json":
            return httpx.Response(200, json=[{"id": "NEW"}])
        return httpx.Response(200, content=b"everything")

    with pytest.raises(httpx.HTTPError, match="ignored the range"):
        await commoncrawl.boards(httpx.MockTransport(whole))


# --- which companies are kept ----------------------------------------------------


def facet(name: str, *places: str) -> dict[str, Any]:
    return {"facetParameter": name, "values": [{"id": p, "descriptor": p} for p in places]}


SITES = {
    # One tenant, two sites: the larger is kept.
    "/wday/cxs/rollsroyce/professional/jobs": (90, [facet("locationCountry", "India", "Germany")]),
    "/wday/cxs/rollsroyce/graduates/jobs": (4, [facet("locationCountry", "India")]),
    "/wday/cxs/wf/Jobs/jobs": (50, [facet("locationCountry", "India")]),
    "/wday/cxs/bakery/Careers/jobs": (30, [facet("locationCountry", "France")]),
    # No country filter: its locations say.
    "/wday/cxs/axis/External/jobs": (7, [facet("locations", "Pune, India")]),
}


def platforms(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/robots.txt":
        refuses = request.url.host.startswith("closed")
        return httpx.Response(200, text="User-agent: *\nDisallow: /" if refuses else "")
    if path in SITES:
        total, facets = SITES[path]
        return httpx.Response(200, json={"total": total, "facets": facets, "jobPostings": []})
    if path == "/professional":
        return httpx.Response(200, text='<meta property="og:description" content="At Rolls-Royce">')
    if path == "/Jobs":
        return httpx.Response(
            200, text='<meta property="og:description" content="Join Wells Fargo">'
        )
    if path == "/v1/boards/druva/jobs":
        return httpx.Response(200, json={"jobs": [{"location": {"name": "Pune, IND"}}]})
    if path == "/v1/boards/druva":
        return httpx.Response(200, json={"name": "\u200eDruva "})
    if path == "/v1/boards/paris/jobs":
        return httpx.Response(200, json={"jobs": [{"location": {"name": "Paris"}}]})
    return httpx.Response(404)


def wd(tenant: str, site: str) -> dict[str, Any]:
    return {"platform": "workday", "config": {"tenant": tenant, "wd": "wd3", "site": site}}


def gh(board: str) -> dict[str, Any]:
    return {"platform": "greenhouse", "config": {"board": board}}


async def test_only_companies_hiring_in_the_wanted_places_are_stored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def boards() -> list[dict[str, Any]]:
        return [
            wd("rollsroyce", "graduates"), wd("rollsroyce", "professional"), wd("axis", "External"),
            wd("bakery", "Careers"), wd("closed", "Careers"), wd("gone", "Careers"),
            wd("accenture", "Campus"), gh("druva"), gh("paris"), gh("gone"), wd("wf", "Jobs"),
        ]  # fmt: skip

    stored: list[dict[str, Any]] = []

    class Server:
        async def add_to_directory(self, companies: list[dict[str, Any]]) -> dict[str, Any]:
            stored.extend(companies)
            return {"added": len(companies)}

    monkeypatch.setattr(directory.commoncrawl, "boards", boards)
    monkeypatch.setattr(directory, "client", Server())
    monkeypatch.setattr(
        directory, "Fetcher", lambda: Fetcher(transport=httpx.MockTransport(platforms))
    )
    listed = [
        {"name": "Accenture", **wd("Accenture", "AccentureCareers")},
        # Listed from its own site, so only its name can match.
        {"name": "Wells Fargo", "platform": "sitemap", "config": {"host": "wellsfargojobs.com"}},
        # Capture only: no platform, so no board to compare.
        {"name": "TCS", "platform": None, "config": {}},
    ]
    seen: list[tuple[int, int, int]] = []

    assert await directory.build(listed, INDIA, lambda *each: seen.append(each)) == 3

    by_name = {row["name"]: row["config"] for row in stored}
    assert set(by_name) == {"Rolls-Royce", "axis", "Druva"}
    assert by_name["Rolls-Royce"]["site"] == "professional"
    # Accenture is on the list, and never checked.
    assert seen[0] == (0, 9, 0) and seen[-1] == (9, 9, 3)


@pytest.mark.parametrize(
    ("tenant", "about", "name"),
    [
        ("rollsroyce", ["Careers", "At Rolls-Royce we"], "Rolls-Royce"),
        ("dxctechnology", ["DXC Technology (NYSE: DXC)"], "DXC Technology"),
        ("ms", ["Careers", "Programs at Morgan Stanley"], None),
        ("fil", [], None),
    ],
)
def test_a_company_is_named_in_its_own_words(
    tenant: str, about: list[str], name: str | None
) -> None:
    assert directory.spelled(tenant, about) == name


def test_a_page_that_only_mentions_a_listed_company_is_not_that_company() -> None:
    assert directory._named("Fidelity", "At Fidelity, we are passionate about finance")
    assert not directory._named(
        "LinkedIn", f"At Wolters Kluwer {'we care ' * 9}. Join us on LinkedIn"
    )
    assert not directory._named("Target", "We target growth")


async def test_a_site_that_refuses_robots_is_never_asked_for_jobs() -> None:
    asked: list[str] = []

    def closed(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(200, text="User-agent: *\nDisallow: /")

    async with Fetcher(transport=httpx.MockTransport(closed)) as http:
        with pytest.raises(directory.RobotsDisallowed):
            await workday.jobs_near(wd("closed", "Careers")["config"], http, INDIA)
    assert asked == ["/robots.txt"]


# --- a run with the switch on ----------------------------------------------------


class Server:
    def __init__(self) -> None:
        self.asked: list[int] = []

    def set_token(self, token: str) -> None: ...

    async def use_run_token(self) -> None: ...

    async def list_career_sources(self, enabled: bool | None = None) -> list[dict[str, Any]]:
        return [{"id": "s1", "name": "Accenture"}]

    async def get_preferences(self) -> dict[str, Any]:
        return {"roles": ["AI"], "locations": ["India"]}

    async def list_directory(self, limit: int) -> list[dict[str, Any]]:
        self.asked.append(limit)
        return [{"id": "d1", "name": "Rubrik", "directory": True}]


@pytest.fixture
def scrapes(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Every scrape a run made; each company it is given finds 4 new jobs."""
    calls: list[dict[str, Any]] = []

    async def run_all(sources, filters=None, on_result=None, limit=None, **more):
        calls.append({"names": [s["name"] for s in sources], "limit": limit, **more})
        for source in sources:
            on_result(source["name"], {"new": 4})

    monkeypatch.setattr(discovery.scrape, "run_all", run_all)
    monkeypatch.setattr(discovery, "client", Server())
    return calls


@pytest.fixture
def builds(monkeypatch: pytest.MonkeyPatch) -> list[Filters]:
    done: list[Filters] = []

    async def build(listed, filters, on_progress) -> int:
        done.append(filters)
        on_progress(50, 50, 7)
        return 7

    monkeypatch.setattr(discovery.directory, "build", build)
    return done


async def go(limit: int | None = None, open_search: bool = True) -> DiscoveryRun:
    await discovery.start("t", "u1", limit, open_search=open_search)
    await discovery.process.inline
    current = await discovery.store.current()
    assert current is not None
    return current[0]


async def test_the_switch_off_searches_only_the_list(
    scrapes: list[dict[str, Any]], builds: list[Filters]
) -> None:
    run = await go(open_search=False)
    assert [call["names"] for call in scrapes] == [["Accenture"]]
    assert builds == [] and run.companies == 1 and run.openCompanies is None


async def test_the_list_comes_first_then_the_directory(
    scrapes: list[dict[str, Any]], builds: list[Filters]
) -> None:
    run = await go()
    assert run.status == "done", run.error
    assert [call["names"] for call in scrapes] == [["Accenture"], ["Rubrik"]]
    # The list has no limit; companies nobody chose always do.
    assert [call["limit"] for call in scrapes] == [None, discovery.OPEN["max_new"]]
    assert scrapes[1]["expire"] is False
    assert (run.companies, run.openCompanies) == (2, 1)
    assert run.directory is not None and run.directory.added == 7


@pytest.mark.parametrize(("limit", "calls"), [(4, [4]), (10, [10, 6]), (500, [500, 50])])
async def test_the_run_limit_covers_both(
    scrapes: list[dict[str, Any]], builds: list[Filters], limit: int, calls: list[int]
) -> None:
    await go(limit)
    assert [call["limit"] for call in scrapes] == calls
    # Nothing left to look for: the directory is not even checked.
    assert len(builds) == len(calls) - 1


async def test_the_directory_is_checked_once_a_month(
    scrapes: list[dict[str, Any]],
    builds: list[Filters],
    monkeypatch: pytest.MonkeyPatch,
    redis: Any,
) -> None:
    await go()
    assert (await go()).directory is None
    assert len(builds) == 1
    [key] = [key async for key in redis.scan_iter(match="jobpilot:directory:*")]
    assert await redis.ttl(key) > 29 * 24 * 3600

    async def elsewhere(self: Server) -> dict[str, Any]:
        return {"roles": ["AI"], "locations": ["Germany"]}

    # The directory holds companies hiring in the old places only.
    monkeypatch.setattr(Server, "get_preferences", elsewhere)
    await go()
    assert len(builds) == 2


async def test_a_failed_check_still_searches_the_companies_known(
    scrapes: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch, redis: Any
) -> None:
    async def build(*_: Any) -> int:
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(discovery.directory, "build", build)
    run = await go()
    assert run.status == "done" and len(scrapes) == 2
    assert run.directory is not None and "no network" in (run.directory.error or "")
    # Not marked done, so the next run tries again.
    assert [key async for key in redis.scan_iter(match="jobpilot:directory:*")] == []


async def test_an_expired_session_ends_the_run(
    scrapes: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def build(*_: Any) -> int:
        raise JobPilotApiError(401, "expired")

    monkeypatch.setattr(discovery.directory, "build", build)
    run = await go()
    assert (run.status, run.error) == ("failed", discovery.EXPIRED)
