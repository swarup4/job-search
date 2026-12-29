"""Which companies are on Workday and Greenhouse, from Common Crawl's public index.

Neither platform lists its customers, but the index names every address the crawl saw, and
a board's address holds the settings its adapter needs. The query service times out on hosts
this large, so the index files are read directly: `cluster.idx` is sorted, so a few range
requests find the blocks for one host, and only those are downloaded (about 20 MB).

This is the one reader outside `sources/http.py`. Its robots.txt is aimed at crawlers and
says so: "of course you are welcome to download our data via https". Nothing about the user
is sent. Lever is not here: it refuses Common Crawl's crawler, so the index has none of it.
"""

from __future__ import annotations

import asyncio
import json
import zlib
from typing import NamedTuple

import httpx

from sources.detect import boards_in
from sources.http import TIMEOUT, USER_AGENT

CRAWLS = "https://index.commoncrawl.org/collinfo.json"
DATA = "https://data.commoncrawl.org"
# Hosts as the index sorts them: reversed, with a comma after each part.
HOSTS = ("com,myworkdayjobs,", "io,greenhouse,boards)/", "io,greenhouse,job-boards)/")
ATTEMPTS = 5
BLOCKS_AT_ONCE = 4
# Close enough to the first line wanted to read the rest in one go.
NEAR = 20_000
LINE = 3_000
# First parts of a path that are the platform's own pages, not a board.
NOT_BOARDS = {"robots", "robots.txt", "job", "search"}


class Block(NamedTuple):
    file: str
    offset: int
    length: int


async def boards(transport: httpx.AsyncBaseTransport | None = None) -> list[dict[str, object]]:
    """Every board the latest crawl saw, once each, as `{platform, config}`."""
    found: dict[tuple[str, ...], dict[str, object]] = {}
    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, transport=transport
    ) as http:
        latest = (await _get(http, CRAWLS)).json()[0]["id"]
        index = f"{DATA}/cc-index/collections/{latest}/indexes"
        size = await _size(http, f"{index}/cluster.idx")
        slots = asyncio.Semaphore(BLOCKS_AT_ONCE)

        async def read(block: Block, host: str) -> None:
            async with slots:
                packed = await _range(
                    http, f"{index}/{block.file}", block.offset, block.offset + block.length - 1
                )
            # 31: a gzip member, header included.
            for line in zlib.decompress(packed, 31).decode(errors="replace").splitlines():
                if line.startswith(host):
                    for platform, config in boards_in(json.loads(line.split(" ", 2)[2])["url"]):
                        if NOT_BOARDS.isdisjoint(config.values()):
                            key = (platform, *(value.casefold() for value in config.values()))
                            found.setdefault(key, {"platform": platform, "config": config})

        for host in HOSTS:
            blocks = await _blocks(http, f"{index}/cluster.idx", size, host)
            await asyncio.gather(*(read(block, host) for block in blocks))
    return list(found.values())


async def _blocks(http: httpx.AsyncClient, url: str, size: int, host: str) -> list[Block]:
    """The blocks that can hold `host`. Each line names a block by its first address, so the
    one before the first match counts too."""
    # "~" sorts after every character an address can hold.
    start, end = await _find(http, url, size, host), await _find(http, url, size, f"{host}~")
    text = (await _range(http, url, start, min(end + NEAR + LINE, size - 1))).decode()
    # The read starts mid-line, unless it starts the file, and may end mid-line.
    lines = text.split("\n")[1 if start else 0 : -1]
    rows = [line.split("\t") for line in lines]
    return [
        Block(row[1], int(row[2]), int(row[3]))
        for row, after in zip(rows, [*rows[1:], ["~"]], strict=True)
        if row[0] < f"{host}~" and after[0] >= host
    ]


async def _find(http: httpx.AsyncClient, url: str, size: int, key: str) -> int:
    """A place in the sorted file at most `NEAR` bytes before the first line from `key` on."""
    low, high = 0, size
    while high - low > NEAR:
        middle = (low + high) // 2
        text = (await _range(http, url, middle, min(middle + LINE, size - 1))).decode()
        lines = text.split("\n")
        if len(lines) > 1 and lines[1] < key:
            low = middle
        else:
            high = middle
    return low


async def _size(http: httpx.AsyncClient, url: str) -> int:
    answer = await _get(http, url, {"Range": "bytes=0-0"})
    return int(answer.headers["Content-Range"].rpartition("/")[2])


async def _range(http: httpx.AsyncClient, url: str, first: int, last: int) -> bytes:
    return (await _get(http, url, {"Range": f"bytes={first}-{last}"})).content


async def _get(
    http: httpx.AsyncClient, url: str, headers: dict[str, str] | None = None
) -> httpx.Response:
    """It answers 503 to a client that asks too fast, so every refusal waits longer."""
    for attempt in range(ATTEMPTS):
        answer = await http.get(url, headers=headers)
        if answer.status_code < 500 and answer.status_code != 429:
            break
        await asyncio.sleep(2.0**attempt)
    answer.raise_for_status()
    # A whole file in place of the part asked for would be 100 MB read as one line.
    if headers and answer.status_code != 206:
        raise httpx.HTTPError(f"{url} ignored the range asked for")
    return answer


if __name__ == "__main__":

    async def main() -> None:
        found = await boards()
        for platform in ("workday", "greenhouse"):
            print(platform, sum(board["platform"] == platform for board in found))

    asyncio.run(main())
