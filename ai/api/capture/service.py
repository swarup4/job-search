"""The extension's Capture button, second half: read the stored page into a job.

    curl -X POST http://127.0.0.1:8001/api/capture/<descriptionId> -H "Authorization: Bearer <token>"

The page is stored first (`POST /job-description` on the API server), so a model that
fails or times out here loses nothing — the capture stays `raw` and can be read again.
One model call: title, company, location, the four details and the posting's brief,
each checked against the page. Analyze then has only the match to do.
"""

from __future__ import annotations

import logging

import httpx

from agents import parsing
from api.capture.models import CaptureResult
from api.usage import store_usage
from config.errors import BadGateway, Unauthorized, Upstream
from config.llm import GenerationError, track_usage
from mcp_servers.jobpilot_api import client
from mcp_servers.jobpilot_api.client import JobPilotApiError

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired. Sign in again and capture the page again."


async def process_capture(description_id: str) -> CaptureResult:
    try:
        with track_usage() as usage:
            try:
                outcome = await parsing.parse_description(description_id)
            finally:
                # A failed parse still spent its tokens.
                await store_usage("capture", None, usage)
        logger.info("capture %s: tokens %s", description_id, usage.summary())
        # A capture of a job that already has its description still names the job.
        if outcome.jobId is None:
            return CaptureResult(parsed=False, reason=outcome.reason)
        job = await client.get_job(outcome.jobId)
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
    except GenerationError as error:
        raise BadGateway(str(error)) from error
    except httpx.HTTPError as error:
        raise BadGateway(f"could not reach the model or the API server: {error}") from error
    return CaptureResult(
        parsed=True,
        jobId=outcome.jobId,
        duplicate=outcome.duplicate,
        title=job.get("title"),
        company=job.get("company"),
        technologies=len(job.get("techStack") or []),
    )
