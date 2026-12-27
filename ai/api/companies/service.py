from __future__ import annotations

import logging

from pydantic import BaseModel

from config.errors import Invalid
from mcp_servers.jobpilot_api import client
from sources import detect as detection
from sources.base import Filters
from sources.detect import Detection
from sources.http import Fetcher
from sources.run import ADAPTERS, BoardError, pull

logger = logging.getLogger(__name__)

# Enough to recognise a board by, and few enough to answer while someone waits.
SAMPLE = 5


class Sample(BaseModel):
    title: str
    location: str


class BoardTest(BaseModel):
    """`matches` is at most `SAMPLE` postings, not a count of what a run would keep."""

    fetched: int = 0
    matches: list[Sample] = []
    # Titles the targets did not match: they show whose board this is, and what it holds.
    otherTitles: list[str] = []
    # Matching postings whose details could not be read.
    failed: int = 0
    blocked: bool = False
    error: str | None = None


async def detect(url: str) -> Detection:
    address = detection.public_address(url)
    if address is None:
        raise Invalid("Paste the address of a careers page, such as https://acme.com/careers")
    async with Fetcher() as http:
        found = await detection.detect(address, http)
    logger.info("careers address: %s", found.platform or found.reason)
    return found


async def test(platform: str, config: dict[str, str]) -> BoardTest:
    if platform not in ADAPTERS:
        raise Invalid(f"there is no adapter for {platform}")
    if "host" in config and detection.public_address(config["host"]) is None:
        raise Invalid("the host must be a public web address")

    saved = Filters.from_preferences(await client.get_preferences())
    # One page a search: whether the board answers, not everything it has.
    filters = saved.model_copy(update={"workdayMaxPages": 1, "skillMaxPages": 1})

    async def nothing_stored(_: str) -> bool:
        return False

    # The name is only written onto postings, and these are thrown away.
    source = {"name": "", "platform": platform, "config": config}
    try:
        async with Fetcher() as http:
            harvest = await pull(source, http, nothing_stored, filters, SAMPLE)
    except BoardError as failure:
        # httpx adds a second line linking to a page about the status code.
        return BoardTest(blocked=failure.blocked, error=str(failure).partition("\n")[0])
    # One title posted many times over says no more than once.
    seen = dict.fromkeys((posting.title, posting.location) for posting in harvest.postings)
    return BoardTest(
        fetched=harvest.fetched,
        matches=[Sample(title=title, location=location) for title, location in seen],
        otherTitles=harvest.otherTitles[:SAMPLE],
        failed=harvest.failed,
    )
