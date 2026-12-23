"""The expiry sweep: ask a board whether postings already stored are still up.

A discovery run only fetches what matches today's Search targets, so a job missing from
a run says nothing about whether it was taken down. The sweep asks each posting's own
detail URL instead. Workday answers 404 for a removed posting, and `posted` or
`canApply` false for one that is closed; only those mark a job expired. Anything else
(a timeout, a 500, robots.txt saying no) leaves it unchecked, to be asked again later.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from config.config import CONFIG
from mcp_servers.jobpilot_api import client
from sources.http import Fetcher, RobotsDisallowed

SWEEP_LIMIT = CONFIG["expiry"]["sweep_limit"]
STALE_DAYS = CONFIG["expiry"]["stale_days"]

# https://{tenant}.{wd}.myworkdayjobs.com/[locale/]{site}/job/... — the shape
# `externalUrl` has, which is what discovery stores as the listing URL.
_WORKDAY = re.compile(
    r"^(?P<origin>https://(?P<tenant>[^./]+)\.wd\d+\.myworkdayjobs\.com)"
    r"/(?:[a-z]{2}-[A-Z]{2}/)?(?P<site>[^/]+)(?P<path>/job/.+)$"
)
GONE = {404, 410}


@dataclass
class Sweep:
    checked: int = 0
    expired: int = 0
    unanswered: int = 0


def detail_url(listing_url: str) -> tuple[str, str] | None:
    """(the site page robots.txt is asked about, the JSON detail URL), or None when the
    listing is not a Workday URL."""
    found = _WORKDAY.match(listing_url)
    if found is None:
        return None
    origin, tenant, site = found["origin"], found["tenant"], found["site"]
    return f"{origin}/{site}/", f"{origin}/wday/cxs/{tenant}/{site}{found['path']}"


async def still_listed(http: Fetcher, listing_url: str) -> bool | None:
    """True or False when the board answered, None when it did not."""
    urls = detail_url(listing_url)
    if urls is None:
        return None
    site, api = urls
    try:
        if not await http.allowed(site):
            return None
        info = (await http.get_json(api)).get("jobPostingInfo") or {}
    except httpx.HTTPStatusError as error:
        return False if error.response.status_code in GONE else None
    except (httpx.HTTPError, RobotsDisallowed, ValueError):
        return None
    return info.get("posted", True) is not False and info.get("canApply", True) is not False


async def sweep(http: Fetcher, limit: int = SWEEP_LIMIT) -> Sweep:
    """Ask about up to `limit` stored jobs, longest-unchecked first, and record each answer."""
    result = Sweep()
    candidates = await client.expiry_candidates(limit, STALE_DAYS)

    async def one(job: dict[str, Any]) -> None:
        listed = await still_listed(http, job["listingUrl"])
        if listed is None:
            result.unanswered += 1
            return
        now = datetime.now(UTC).isoformat()
        changes = {"checkedAt": now} if listed else {"checkedAt": now, "expiredAt": now}
        await client.update_job(job["id"], changes)
        result.checked += 1
        result.expired += 0 if listed else 1

    await asyncio.gather(*(one(job) for job in candidates))
    return result


if __name__ == "__main__":
    print(
        detail_url(
            "https://accenture.wd103.myworkdayjobs.com/AccentureCareers/job/Pune/Engineer_R1"
        )
    )
    print(detail_url("https://acme.wd3.myworkdayjobs.com/en-US/Careers/job/Austin/Lead_R2"))
