"""Stored answers suggested for a form's unanswered questions.

    curl -X POST http://127.0.0.1:8001/api/answers/suggest -H "Authorization: Bearer <token>" \\
        -H "Content-Type: application/json" -d '{"questions": ["When can you join?"]}'
"""

from __future__ import annotations

import logging

import httpx

from agents import answers
from agents.answers import Suggestion
from api.usage import store_usage
from config.errors import BadGateway, Unauthorized, Upstream
from config.llm import GenerationError, track_usage
from mcp_servers.jobpilot_api.client import JobPilotApiError
from rag import EmbeddingError

logger = logging.getLogger(__name__)

EXPIRED = "Your session expired. Sign in to the extension again."


async def suggest(questions: list[str]) -> list[Suggestion]:
    try:
        with track_usage() as usage:
            try:
                suggestions = await answers.suggest(questions)
            finally:
                await store_usage("answers", None, usage)
    except JobPilotApiError as error:
        if error.status == 401:
            raise Unauthorized(EXPIRED) from error
        raise Upstream(error.status, error.detail) from error
    except (GenerationError, EmbeddingError) as error:
        raise BadGateway(str(error)) from error
    except httpx.HTTPError as error:
        raise BadGateway(f"could not reach the model or the API server: {error}") from error
    logger.info(
        "answer suggestions: %d of %d matched, tokens %s",
        sum(suggestion.key is not None for suggestion in suggestions),
        len(suggestions),
        usage.summary(),
    )
    return suggestions
