import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo.errors import DuplicateKeyError

from config.database import connect, disconnect
from config.errors import DomainError, handle_domain_error, handle_duplicate_key
from config.logging import configure_logging
from middleware import REQUEST_ID_HEADER, AccessLogMiddleware, ErrorHandlingMiddleware
from modules import (
    account,
    application,
    career_source,
    error_log,
    job,
    job_description,
    llm_usage,
    match,
    preference,
    profile,
    progress,
    resume,
    resume_chunk,
    skill_inventory,
    status,
    tailored_profile,
    template,
)

MODULES = (
    job,
    job_description,
    match,
    resume,
    tailored_profile,
    resume_chunk,
    skill_inventory,
    template,
    application,
    profile,
    account,
    career_source,
    preference,
    status,
    progress,
    error_log,
    llm_usage,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await connect()
    yield
    await disconnect()


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title="JobPilot API", version="1.0.0", lifespan=lifespan)

    # The last middleware added is the OUTERMOST, so this list reads inside-out.
    # Error handling sits inside the access log, so the log sees the 500 it produces;
    # both sit inside CORS, because a response built outside CORSMiddleware comes back
    # without CORS headers and the browser reports a network error instead of a status.
    app.add_middleware(ErrorHandlingMiddleware)
    app.add_middleware(AccessLogMiddleware)

    app.add_middleware(
        CORSMiddleware,
        # NFR-4: the local dashboard and the unpacked extension. Nothing else.
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_origin_regex=r"^chrome-extension://[a-p]{32}$",
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )

    # Every service error reaches HTTP here — see errors.py.
    app.add_exception_handler(DomainError, handle_domain_error)
    app.add_exception_handler(DuplicateKeyError, handle_duplicate_key)

    # Authentication is declared per route, not here — see any router.
    for module in MODULES:
        app.include_router(module.router, prefix=f"/api/{module.NAME}")

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        # NFR-4 — bind loopback, never 0.0.0.0.
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        reload=True,
        # The dashboard's step stream never ends by itself; without this a reload waits on it.
        timeout_graceful_shutdown=2,
    )
