"""A background run's progress as server-sent events, read from its Redis list (the
worker writes it; see api/runs.py).

Every event is kept for the life of the run, so opening the stream is also how a page
finds your latest run: it replays from `run_started`, which carries the run itself
(each run's route answers 204 when there is none).
Events that already existed when the stream opened are marked `replay: true`, so a page
joining late can show them without announcing them again. `Last-Event-ID` resumes after
a dropped connection. The stream closes after `run_done`.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse

from config import broker as queue
from config.config import CONFIG

KEEPALIVE_SECONDS = CONFIG["api"]["keepalive_seconds"]
# How often a stream over a Redis log looks for new events; the worker that writes them
# is another process, so there is no in-memory wake-up to wait on.
POLL_SECONDS = 0.5


def stamped(event: dict[str, Any]) -> dict[str, Any]:
    # Stamped here so a page that joins late can still time each step it replays.
    return {**event, "at": datetime.now(UTC).isoformat()}


def _frame(index: int, event: dict[str, Any], replay: bool) -> str:
    data = json.dumps({**event, "replay": replay}, default=str)
    return f"id: {index}\nevent: {event['type']}\ndata: {data}\n\n"


def _first_index(last_event_id: str | None) -> int:
    return int(last_event_id) + 1 if last_event_id and last_event_id.isdigit() else 0


def stream_redis_log(
    request: Request,
    key: str,
    last_event_id: str | None,
    is_current: Callable[[], Awaitable[bool]],
) -> StreamingResponse:
    """`is_current` turns false once a newer run replaces this one."""

    async def events() -> AsyncIterator[str]:
        index = _first_index(last_event_id)
        joined_at = await queue.redis.llen(key)
        quiet = 0.0
        while True:
            if not await is_current():
                return
            for raw in await queue.redis.lrange(key, index, -1):
                event = json.loads(raw)
                yield _frame(index, event, index < joined_at)
                index += 1
                quiet = 0.0
                if event["type"] == "run_done":
                    return
            if await request.is_disconnected():
                return
            await asyncio.sleep(POLL_SECONDS)
            quiet += POLL_SECONDS
            if quiet >= KEEPALIVE_SECONDS:
                quiet = 0.0
                yield ": keepalive\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
