"""Domain errors, and the one place they become HTTP responses.

A service raises the error that describes what went wrong; the handler registered
in `main.py` turns it into a response. Routers catch nothing.
"""

from fastapi import Request
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError


class DomainError(Exception):
    status: int = 400


class Unauthorized(DomainError):
    status = 401


class Forbidden(DomainError):
    status = 403


class NotFound(DomainError):
    status = 404


class Conflict(DomainError):
    status = 409


class Invalid(DomainError):
    status = 422


async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    # `detail` stays a plain string — the dashboard's axios interceptor reads it directly.
    return JSONResponse(
        status_code=exc.status,
        content={
            "detail": str(exc),
            "request_id": getattr(request.state, "request_id", None),
        },
    )


async def handle_duplicate_key(request: Request, exc: DuplicateKeyError) -> JSONResponse:
    """A unique index refusing a write is a conflict — a double click, a racing
    signup, a second capture for one job — not a server fault."""
    return await handle_domain_error(request, Conflict("that already exists"))
