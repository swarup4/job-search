"""The task queue: a Redis broker for the worker and a scheduler that reads `schedule` labels.

Run both from ai/, naming the task modules after the target so their labels load:

    taskiq worker config.broker:broker <task modules>
    taskiq scheduler config.broker:scheduler <task modules>

`worker.py` names the task modules: `taskiq worker worker:broker --workers 1`.
"""

from __future__ import annotations

import os

from redis.asyncio import Redis
from taskiq import TaskiqScheduler
from taskiq.schedule_sources import LabelScheduleSource
from taskiq_redis import RedisStreamBroker

from config.config import CONFIG

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")

# The worker acknowledges a task once it finishes, so one killed mid-run (a crash, a
# restart) is delivered again after the redelivery window instead of being lost.
broker = RedisStreamBroker(
    url=REDIS_URL,
    idle_timeout=CONFIG["queue"]["redeliver_after_minutes"] * 60_000,
)

# Run state the API process and the worker both read: what a run is doing lives here, not
# in either process's memory, so restarting one does not lose it.
redis = Redis.from_url(REDIS_URL, decode_responses=True)

# Run exactly one scheduler; a second would send every scheduled task twice.
scheduler = TaskiqScheduler(broker=broker, sources=[LabelScheduleSource(broker)])
