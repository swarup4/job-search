"""The jobpilot MCP server: read-only tools over your own JobPilot data, on stdio.

It acts as whoever owns `JOBPILOT_PAT`, a read token made in Settings. The API refuses
that token on every write, so no tool here can change anything even by mistake.
"""

from __future__ import annotations

import os
import sys
from typing import Any, Literal

from fastmcp import FastMCP

import config  # noqa: F401 — imported for its .env load
from mcp_servers.jobpilot_api import client

TOKEN_PREFIX = "jp_pat_"
MAX_LIMIT = 50

Stage = Literal["shortlisted", "staged", "submitted"]

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}

mcp = FastMCP(
    "jobpilot", instructions="Read-only access to your own JobPilot jobs, matches and applications."
)


def _page(rows: list[dict[str, Any]], limit: int, skip: int) -> dict[str, Any]:
    # `total` comes back with every list so the model never counts rows itself.
    limit = max(1, min(limit, MAX_LIMIT))
    skip = max(0, skip)
    return {"total": len(rows), "skip": skip, "items": rows[skip : skip + limit]}


@mcp.tool(annotations=READ_ONLY)
async def job_search(
    keywords: list[str] | None = None,
    title: str | None = None,
    company: str | None = None,
    location: str | None = None,
    posted_within_days: int | None = None,
    limit: int = 10,
    skip: int = 0,
) -> dict[str, Any]:
    """Search stored jobs; every keyword must appear in the description. Returns total and one page."""
    filters: dict[str, Any] = {
        "keywords": keywords or [],
        "title": title,
        "company": company,
        "location": location,
        "postedWithin": posted_within_days,
        "limit": max(1, min(limit, MAX_LIMIT)),
        "skip": max(0, skip),
    }
    return await client.search_jobs(
        {key: value for key, value in filters.items() if value is not None}
    )


@mcp.tool(annotations=READ_ONLY)
async def job_get(job_id: str) -> dict[str, Any]:
    """One job by id: listing, description, and your own state on it."""
    return await client.get_job_details(job_id)


@mcp.tool(annotations=READ_ONLY)
async def match_get(job_id: str) -> dict[str, Any]:
    """Your match for one job: score, present and missing requirements with quotes, risks."""
    return await client.get_match(job_id)


@mcp.tool(annotations=READ_ONLY)
async def shortlist(limit: int = 20, skip: int = 0) -> dict[str, Any]:
    """Your shortlisted jobs with match counts. Returns total and one page."""
    return _page(await client.get_shortlist(), limit, skip)


@mcp.tool(annotations=READ_ONLY)
async def applications(
    stage: Stage | None = None, limit: int = 20, skip: int = 0
) -> dict[str, Any]:
    """Your applications by stage (shortlisted, staged, submitted), newest first. Omit stage for all three."""
    tracker = await client.get_tracker()
    stages: tuple[Stage, ...] = (stage,) if stage else ("shortlisted", "staged", "submitted")
    return {name: _page(tracker[name], limit, skip) for name in stages}


@mcp.tool(annotations=READ_ONLY)
async def status() -> dict[str, Any]:
    """Every count the dashboard shows: badges, pipeline columns, jobs, last discovery, profile."""
    return await client.get_status()


@mcp.tool(annotations=READ_ONLY)
async def profile_get() -> dict[str, Any]:
    """Your profile: identity, experience, education, skills and certifications."""
    return await client.get_profile()


def main() -> None:
    token = os.environ.get("JOBPILOT_PAT", "").strip()
    if not token.startswith(TOKEN_PREFIX):
        sys.exit(
            "JOBPILOT_PAT is missing or not a personal access token. Create one in "
            "Settings → API tokens and pass it in the MCP server's environment."
        )
    # Set before the event loop starts, so every tool call's context inherits it.
    client.set_token(token)
    mcp.run()


if __name__ == "__main__":
    main()
