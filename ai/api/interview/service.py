"""The Prepare button: one interview prep pack, built and stored in the request. One
model call, so the page waits for it, as Tailor resume does."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from agents import interview
from agents.interview import NotScored
from api.usage import store_usage
from config.errors import BadGateway, Conflict, Unauthorized, Upstream
from config.llm import GenerationError, track_usage
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired. Sign in again and retry."


async def build(job_id: str) -> dict[str, Any]:
    try:
        with track_usage() as usage:
            try:
                pack = await interview.build_prep(job_id)
            finally:
                # A failed build still spent its tokens.
                await store_usage("interview", None, usage)
        logger.info("interview prep %s: tokens %s", job_id, usage.summary())
        return pack
    except NotScored as error:
        raise Conflict(str(error)) from error
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
    except GenerationError as error:
        raise BadGateway(str(error)) from error
    except httpx.HTTPError as error:
        raise BadGateway(f"could not reach the model or the API server: {error}") from error
