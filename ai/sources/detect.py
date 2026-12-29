"""Which platform a careers address is on, and the settings its adapter needs.

A board's own address says it outright. A company's branded site usually links to or
embeds its board, so that page is fetched once and searched. Failing that, the site itself
may be readable: as a Zwayam or Avature site, or through a SuccessFactors search page or its sitemap. Nothing is guessed: no
board found, or several, is said rather than picked from.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
from html import unescape
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field

from sources import avature, sitemap, successfactors, zwayam
from sources.http import Fetcher, RobotsDisallowed

_NAME = r"[\w-]+(?:\.[\w-]+)*"
_WORKDAY = re.compile(
    r"https?://(?P<tenant>[\w-]+)\.(?P<wd>wd\d+)\.myworkdayjobs\.com"
    r"/(?:wday/cxs/[\w-]+/)?(?:[a-z]{2}(?:-[A-Za-z]{2})?/)?(?!wday\b)(?P<site>[\w-]+)"
)
_GREENHOUSE = re.compile(
    r"https?://(?:(?:job-)?boards\.greenhouse\.io/(?:embed/job_board(?:/js)?\?(?:[^\"'\s]*&)?for=|(?!embed\b))"
    rf"|boards-api\.greenhouse\.io/v1/boards/)(?P<board>{_NAME})"
)
_LEVER = re.compile(rf"https?://(?:jobs\.lever\.co|api\.lever\.co/v0/postings)/(?P<board>{_NAME})")
_ORACLE = re.compile(
    r"https?://(?P<host>[\w.-]+)/hcmUI/CandidateExperience/[\w-]+/sites/(?P<site>[\w-]+)"
)
_BOARDS = {"workday": _WORKDAY, "greenhouse": _GREENHOUSE, "lever": _LEVER}
_SITE_NUMBER = re.compile(r"siteNumber=([\w-]+)")

UNREACHABLE = "The site could not be reached. Check the address, or try later."
REFUSED = {401, 403}
CAPTURE = "Add it as Capture only, and save its jobs with the extension."


class Detection(BaseModel):
    """`platform` is None when no adapter here can read the address; `reason` says why."""

    careersUrl: str
    platform: str | None = None
    config: dict[str, str] = Field(default_factory=dict)
    # The site refuses crawlers, so the company can only be Capture only.
    blocked: bool = False
    reason: str | None = None


def public_address(url: str) -> str | None:
    """The address with its scheme, or None when it is not a public web page: this tier
    fetches what it is given, and must not be pointed at this machine or its network."""
    url = url.strip()
    if "://" not in url:
        url = f"https://{url}"
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        # Raises for a port that is not one.
        _ = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or "." not in host or host.endswith(".local"):
        return None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return url
    return None


async def detect(url: str, http: Fetcher) -> Detection:
    """`url` is one `public_address` accepted."""
    found = Detection(careersUrl=url)
    boards = boards_in(url)
    try:
        oracle = _ORACLE.match(url)
        page = None
        if not boards and oracle is None:
            page = _links(await http.get_text(url))
            boards = boards_in(page)
            sites = {match[0]: match for match in _ORACLE.finditer(page)}
            if len(boards) + len({match["host"] for match in sites.values()}) > 1:
                names = [_label(platform, config) for platform, config in boards]
                names += [f"oracle ({match['host']})" for match in sites.values()]
                found.reason = (
                    f"This page links to several job boards: {', '.join(sorted(set(names))[:5])}. "
                    "Open the one you want and paste its address."
                )
                return found
            oracle = next(iter(sites.values()), None)
        if boards:
            found.platform, found.config = boards[0]
            if found.platform == "workday":
                board = "https://{tenant}.{wd}.myworkdayjobs.com/{site}/".format(**found.config)
                if not await http.allowed(board):
                    raise RobotsDisallowed(board)
            return found
        if oracle is not None:
            return await _oracle(found, oracle, http)
        host = (urlsplit(url).hostname or "").lower()
        for platform, adapter in (("zwayam", zwayam), ("avature", avature)):
            settings = await adapter.config_in(page or "", host, http)
            if settings is not None:
                found.platform, found.config = platform, settings
                return found
        # A site often has both; its own search can narrow by country and by skill.
        for platform, adapter in (("successfactors", successfactors), ("sitemap", sitemap)):
            if await adapter.readable(host, http):
                found.platform, found.config = platform, {"host": host}
                return found
    except RobotsDisallowed as refused:
        if http.robots_unread(refused.url):
            found.reason = UNREACHABLE
            return found
        found.blocked = True
        found.reason = f"The site's robots.txt does not allow it to be read. {CAPTURE}"
        return found
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        found.blocked = status in REFUSED
        found.reason = (
            f"The site refuses automated visits ({status}). {CAPTURE}"
            if found.blocked
            else f"The page answered with an error ({status}). Check the address, or try later."
        )
        return found
    except httpx.HTTPError:
        found.reason = UNREACHABLE
        return found
    found.reason = (
        "No supported job board was found on this page. Open the company's job list and paste "
        f"that address, or: {CAPTURE[0].lower()}{CAPTURE[1:]}"
    )
    return found


async def _oracle(found: Detection, link: re.Match[str], http: Fetcher) -> Detection:
    """The site number comes from the page, not the address: an address may carry the
    site's name, and Oracle answers a wrong number with the host's default site."""
    numbers = set(_SITE_NUMBER.findall(_links(await http.get_text(link[0]))))
    if len(numbers) != 1:
        found.reason = "This is an Oracle careers site, but its site number could not be read."
        return found
    found.platform = "oracle"
    found.config = {"host": link["host"].lower(), "site": numbers.pop()}
    return found


def _links(html: str) -> str:
    """Page source with the escaping undone that hides an address inside a script."""
    return unescape(html).replace("\\/", "/").replace("\\u0026", "&")


def boards_in(text: str) -> list[tuple[str, dict[str, str]]]:
    """Every distinct board named, ignoring case."""
    found: dict[str, tuple[str, dict[str, str]]] = {}
    for platform, pattern in _BOARDS.items():
        for match in pattern.finditer(text):
            config = match.groupdict()
            found.setdefault(_label(platform, config).lower(), (platform, config))
    return list(found.values())


def _label(platform: str, config: dict[str, str]) -> str:
    return f"{platform} ({'/'.join(config.values())})"


if __name__ == "__main__":

    async def main() -> None:
        async with Fetcher() as http:
            for url in ("https://jobs.lever.co/paytm", "https://www.mongodb.com/company/careers"):
                print((await detect(url, http)).model_dump())

    asyncio.run(main())
