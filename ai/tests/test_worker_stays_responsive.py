"""A stalled worker loses its Redis connection and dies in the middle of a run."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator

import httpx

from config import broker as queue
from sources.base import Filters, Posting
from sources.http import Fetcher
from sources.search import Row, harvest_search


async def test_parsing_many_job_pages_does_not_hold_up_the_loop() -> None:
    async def titled(title: str, place: str, most: int) -> AsyncIterator[list[Row]]:
        yield [Row(f"https://jobs.acme.com/{n}", "AI Engineer") for n in range(10)]

    def read(page: str, url: str) -> Posting:
        time.sleep(0.05)
        return Posting(
            refId=url, title="AI Engineer", company="A", location="India", listingUrl=url, html="x"
        )

    async def is_stored(url: str) -> bool:
        return False

    longest = 0.0

    async def watch() -> None:
        nonlocal longest
        while True:
            before = time.monotonic()
            await asyncio.sleep(0.005)
            longest = max(longest, time.monotonic() - before)

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404 if request.url.path == "/robots.txt" else 200)

    filters = Filters(titles=["AI"], locations=["India"], workdayMaxPages=1)
    watching = asyncio.create_task(watch())
    async with Fetcher(transport=httpx.MockTransport(answer)) as http:
        harvest = await harvest_search(titled, titled, read, http, is_stored, filters, None)
    watching.cancel()
    assert len(harvest.postings) == 10
    # In a row on the loop, the ten take half a second.
    assert longest < 0.25


def test_redis_waits_well_past_the_queues_own_block() -> None:
    timeout = queue.broker.connection_pool.connection_kwargs["socket_timeout"]
    assert timeout * 1000 > queue.broker.block * 10
