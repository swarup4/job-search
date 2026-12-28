"""The task queue: a Redis broker for the worker and a scheduler that reads `schedule` labels.

Run both from ai/, naming the task modules after the target so their labels load:

    taskiq worker config.broker:broker <task modules>
    taskiq scheduler config.broker:scheduler <task modules>

`worker.py` names the task modules: `taskiq worker worker:broker --workers 1`.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis
from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_redis import RedisStreamBroker

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
# Must outlast one wait for work plus any time the worker is too busy to read the answer.
# With the client's default of 5 seconds, a worker busy for 3 lost its connection mid-run.
SOCKET_TIMEOUT = 60


class CleaningBroker(RedisStreamBroker):
    """Deletes a task's message once it is acknowledged. The stock broker leaves it in the
    stream forever, and each one carries the caller's token."""

    def _ack_generator(self, id: str, queue_name: str) -> Callable[[], Awaitable[None]]:
        acknowledge = super()._ack_generator(id, queue_name)

        async def ack_and_delete() -> None:
            await acknowledge()
            async with Redis(connection_pool=self.connection_pool) as connection:
                await connection.xdel(queue_name, id)

        return ack_and_delete


broker = CleaningBroker(
    url=REDIS_URL,
    # The default is a new name per start, and the queue remembers every one of them.
    consumer_name="worker",
    # Redis answers as soon as there is work, so a longer wait only means fewer requests.
    # But a worker told to stop finishes its wait first.
    xread_block=5_000,
    socket_timeout=SOCKET_TIMEOUT,
)

# Run state the API process and the worker both read: what a run is doing lives here, not
# in either process's memory, so restarting one does not lose it.
redis = Redis.from_url(REDIS_URL, decode_responses=True, socket_timeout=SOCKET_TIMEOUT)

# Run exactly one scheduler; a second would send every scheduled task twice.
scheduler = TaskiqScheduler(broker=broker, sources=[LabelScheduleSource(broker)])
