"""A background run whose work happens in the Taskiq worker (`worker.py`), shared with
the API process through Redis: the run's fields, its results, its progress events and
the worker's heartbeat. So restarting the API leaves a run going, and the API can still
answer for it.

One run per kind at a time. Keys: `jobpilot:<kind>:current` names the latest run, and
`jobpilot:<kind>:<run id>:<name>` holds its parts. All of them are deleted a minute after
the run ends. Each also has an expiry from the start, so Redis deletes what a dead worker left.
Every event, and every new run, is also published on `jobpilot:<kind>:changed`, which
wakes the open streams.

A running run nobody has heartbeated for in `dead_after_seconds` is failed by the API
the next time anyone asks: the worker is gone, and nothing else would ever end it.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import Request, Response, status
from pydantic import BaseModel

from api.events import stamped, stream_redis_log
from config import broker as queue
from config.config import CONFIG
from config.errors import Conflict

logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = CONFIG["queue"]["heartbeat_seconds"]
DEAD_AFTER_SECONDS = CONFIG["queue"]["dead_after_seconds"]
KEEP_FINISHED_SECONDS = CONFIG["queue"]["keep_finished_seconds"]
EXPIRE_SECONDS = CONFIG["queue"]["expire_hours"] * 3600

WORKER = "cd ai && .venv/bin/taskiq worker worker:broker --workers 1"
NO_WORKER = (
    f"The background worker stopped, or was never started. Start it with `{WORKER}`, "
    "then run again — work already finished is kept."
)


class RunStore[Run: BaseModel]:
    """`Run` is a run model: `id`, `status`, `error`, `startedAt`, `finishedAt` and
    `results`, plus fields of its own."""

    def __init__(
        self,
        kind: str,
        model: type[Run],
        done_event: Callable[[Run, dict[str, Any] | None], dict[str, Any]],
    ) -> None:
        """`done_event(run, usage)` is the kind's `run_done` event, also sent for a run
        failed here for want of a worker."""
        self.kind = kind
        self.model = model
        self.done_event = done_event
        self.current_key = f"jobpilot:{kind}:current"
        self.channel = f"jobpilot:{kind}:changed"

    def key(self, run_id: str, name: str) -> str:
        return f"jobpilot:{self.kind}:{run_id}:{name}"

    async def load(self, run_id: str) -> Run | None:
        fields = await queue.redis.hgetall(self.key(run_id, "run"))
        if not fields:
            return None
        results = await queue.redis.lrange(self.key(run_id, "results"), 0, -1)
        return self.model.model_validate(
            {**{name: json.loads(value) for name, value in fields.items()},
             "results": [json.loads(result) for result in results]}
        )  # fmt: skip

    async def write(self, run_id: str, name: str, command: str, *args: Any, **kwargs: Any) -> Any:
        """Run one Redis write command on a part of the run, and set its expiry in the same
        step. Every part is written here, so none can be left behind."""
        key = self.key(run_id, name)
        async with queue.redis.pipeline() as pipe:
            getattr(pipe, command)(key, *args, **kwargs)
            pipe.expire(key, EXPIRE_SECONDS)
            return (await pipe.execute())[0]

    async def save(self, run: Run, *names: str) -> None:
        """Those fields of the run, or all but its results."""
        await self.write(run.id, "run", "hset", mapping=_fields(run, names))

    async def emit(self, run_id: str, event: dict[str, Any]) -> None:
        await self.append(run_id, json.dumps(stamped(event), default=str))

    async def append(self, run_id: str, line: str) -> None:
        await self.write(run_id, "events", "rpush", line)
        await queue.redis.publish(self.channel, run_id)

    async def begin(self, run: Run, owner: str) -> None:
        run_id: str = run.id
        await self.save(run)
        await self.write(run_id, "owner", "set", owner)
        await queue.redis.set(self.current_key, run_id, ex=EXPIRE_SECONDS)
        await queue.redis.publish(self.channel, run_id)

    async def end(self, run: Run, done_event: dict[str, Any], *names: str) -> None:
        """Save the end state (`status`, `error`, `finishedAt` and `names`), send `run_done`,
        and delete the run in a minute."""
        # The pointer comes first: once the end is saved, a new run may take it over.
        if await queue.redis.get(self.current_key) == run.id:
            await queue.redis.expire(self.current_key, KEEP_FINISHED_SECONDS)
        await self.save(run, "status", "error", "finishedAt", *names)
        await self.emit(run.id, done_event)
        async for key in queue.redis.scan_iter(match=self.key(run.id, "*")):
            await queue.redis.expire(key, KEEP_FINISHED_SECONDS)

    async def current(self) -> tuple[Run, str | None] | None:
        """The latest run and its owner, failed first if its worker is gone."""
        run_id = await queue.redis.get(self.current_key)
        run = await self.load(run_id) if run_id else None
        if run is None:
            return None
        owner = await queue.redis.get(self.key(run_id, "owner"))
        age = (datetime.now(UTC) - run.startedAt).total_seconds()
        alive = await queue.redis.exists(self.key(run_id, "alive"))
        if run.status == "running" and not alive and age > DEAD_AFTER_SECONDS:
            run.status, run.error, run.finishedAt = "failed", NO_WORKER, datetime.now(UTC)
            await self.end(run, self.done_event(run, None))
            logger.error("%s run %s: no worker heartbeat, marked failed", self.kind, run_id)
        return run, owner

    async def running(self, account_id: str, busy: str) -> Run | None:
        """Your run if one is going; `Conflict(busy)` if someone else's is."""
        current = await self.current()
        if current is None or current[0].status != "running":
            return None
        if current[1] != account_id:
            raise Conflict(busy)
        return current[0]

    async def claim(self, run_id: str) -> Run | None:
        """For the worker: the run, unless it is no longer the current one or no longer
        running (replaced, or failed for want of a worker) — then there is nothing to do."""
        run = await self.load(run_id)
        if (
            run is None
            or run.status != "running"
            or await queue.redis.get(self.current_key) != run_id
        ):
            logger.info("%s run %s is not the one to run; skipped", self.kind, run_id)
            return None
        return run

    async def events(
        self, request: Request, account_id: str, last_event_id: str | None
    ) -> Response:
        current = await self.current()
        if current is None or current[1] != account_id:
            # "You have no run yet" is an answer, not an error: nothing to stream.
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        run_id: str = current[0].id

        async def is_current() -> bool:
            latest = await self.current()
            return latest is not None and latest[0].id == run_id

        return stream_redis_log(
            request, self.key(run_id, "events"), self.channel, last_event_id, is_current
        )

    def writer(self, run: Run) -> RunWriter[Run]:
        return RunWriter(self, run)


class RunWriter[Run: BaseModel]:
    """The worker's side of one run. The agents report through synchronous callbacks, so
    `emit`, `record` and `save` queue their writes for one task, which keeps them in the
    order they were made; it also heartbeats until the run is finished."""

    def __init__(self, store: RunStore[Run], run: Run) -> None:
        self.store = store
        self.run = run
        self.run_id: str = run.id
        self._ops: asyncio.Queue[Callable[[], Awaitable[Any]] | None] = asyncio.Queue()
        self._writer = asyncio.create_task(self._write())
        self._heartbeat = asyncio.create_task(self._beat())

    def emit(self, event: dict[str, Any]) -> None:
        line = json.dumps(stamped(event), default=str)
        self._ops.put_nowait(lambda: self.store.append(self.run_id, line))

    def record(self, result: BaseModel) -> None:
        """One finished item: appended to the run's results."""
        line = result.model_dump_json()
        self._ops.put_nowait(lambda: self.store.write(self.run_id, "results", "rpush", line))

    def save(self, *names: str) -> None:
        # Taken now, so a later change to the run cannot leak into an earlier write.
        fields = _fields(self.run, names)
        self._ops.put_nowait(lambda: self.store.write(self.run_id, "run", "hset", mapping=fields))

    async def finish(self, done_event: dict[str, Any], *names: str) -> None:
        """End the run (see `RunStore.end`), and wait until everything is written."""
        self._ops.put_nowait(lambda: self.store.end(self.run, done_event, *names))
        self._heartbeat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await self._heartbeat
        self._ops.put_nowait(None)
        await self._writer
        await queue.redis.delete(self.store.key(self.run_id, "alive"))

    async def _write(self) -> None:
        while (op := await self._ops.get()) is not None:
            await op()

    async def _beat(self) -> None:
        while True:
            await queue.redis.set(self.store.key(self.run_id, "alive"), "1", ex=DEAD_AFTER_SECONDS)
            await asyncio.sleep(HEARTBEAT_SECONDS)


def _fields(run: BaseModel, names: tuple[str, ...]) -> dict[str, str]:
    dumped = run.model_dump(mode="json", exclude={"results"})
    return {name: json.dumps(dumped[name]) for name in names or dumped}
