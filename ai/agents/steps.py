"""Step records on the server: started before a model call, finished once its output
is saved, so a page reload or a dropped stream never loses track of a job."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any, Literal

from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

# One owner's change endpoint, bound to its job (and step), taking the change body.
ChangeStep = Callable[[dict[str, Any]], Awaitable[Any]]

# The server's limit on `error`.
MAX_ERROR = 500


def process(job_id: str) -> ChangeStep:
    return partial(client.change_process_step, job_id)


def match(job_id: str) -> ChangeStep:
    return partial(client.change_match_step, job_id)


def application(job_id: str, step: Literal["tailor", "interviewPrep"]) -> ChangeStep:
    return partial(client.change_application_step, job_id, step)


async def start(change: ChangeStep, run_id: str | None = None) -> bool:
    """True when this caller now owns the running step. False when the server refused,
    as it does while another run holds the step: that run will finish it."""
    return await _send(change, {"state": "running", "runId": run_id})


async def finish(change: ChangeStep, error: str | None = None, note: str | None = None) -> None:
    if error:
        await _send(change, {"state": "failed", "error": error[:MAX_ERROR], "note": note})
    else:
        await _send(change, {"state": "done", "note": note})


async def _send(change: ChangeStep, body: dict[str, Any]) -> bool:
    """A refused record is logged, never raised: the record must not cost the work it
    describes. A dead token is the exception, since every later call fails the same way."""
    try:
        await change(body)
    except JobPilotApiError as error:
        if error.status == 401:
            raise
        logger.warning("step record %s refused: %s", body["state"], error)
        return False
    return True
