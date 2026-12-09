"""The Tailor resume button: one job, answered in the same request.

Unlike discovery and analysis this is not a background run — it is one LLM call and a
handful of reads, a few seconds end to end, so the page simply waits for the result.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from agents import cuts, steps, tailoring
from agents.cuts import CutRefused
from agents.tailoring import NoBaseResume, NoCurrentRole, SelectionGateNotPassed
from api.usage import store_usage
from config.errors import BadGateway, Conflict, Invalid, Unauthorized, Upstream
from config.llm import GenerationError, track_usage
from mcp_servers.jobpilot_api.client import JobPilotApiError
from rag import EmbeddingError

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired. Sign in again and retry."


async def tailor(job_id: str) -> dict[str, Any]:
    record = steps.application(job_id, "tailor")
    try:
        recording = await steps.start(record)
        with track_usage() as usage:
            try:
                resume = await tailoring.tailor(job_id)
            except Exception as error:
                if recording:
                    await steps.finish(record, error=str(error) or type(error).__name__)
                raise
            finally:
                # A failed tailoring still spent its tokens.
                await store_usage("tailoring", None, usage)
        if recording:
            await steps.finish(record)
        logger.info("tailoring %s: tokens %s", job_id, usage.summary())
        return resume
    except (SelectionGateNotPassed, NoBaseResume) as error:
        raise Conflict(str(error)) from error
    except NoCurrentRole as error:
        raise Invalid(str(error)) from error
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
    except GenerationError as error:
        raise BadGateway(str(error)) from error
    except httpx.HTTPError as error:
        raise BadGateway(f"could not reach the model or the API server: {error}") from error


async def suggest_cuts(job_id: str) -> list[dict[str, Any]]:
    try:
        return await cuts.suggest_cuts(job_id)
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
    except EmbeddingError as error:
        raise BadGateway(str(error)) from error
    except httpx.HTTPError as error:
        raise BadGateway(
            f"could not reach the embedding model or the API server: {error}"
        ) from error


async def apply_cuts(job_id: str, lines: list[str]) -> dict[str, Any]:
    try:
        return await cuts.apply_cuts(job_id, lines)
    except CutRefused as error:
        raise Invalid(str(error)) from error
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
