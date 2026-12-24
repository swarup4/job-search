"""The jobpilot MCP server: read-only tools over your own JobPilot data, on stdio.

It acts as whoever owns `JOBPILOT_PAT`, a read token made in Settings. The API refuses
that token on every write, so no tool here can change your JobPilot data even by
mistake. The one local side effect is `resume_pdf` saving a PDF into `PDF_DIR`.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Literal

from fastmcp import FastMCP

import config  # noqa: F401 — imported for its .env load
from mcp_servers.jobpilot_api import client

TOKEN_PREFIX = "jp_pat_"
MAX_LIMIT = 50

Stage = Literal["shortlisted", "staged", "submitted"]

# Where resume_pdf saves what it compiles. The tool returns the path, not the PDF, so a
# compile costs a few tokens of context instead of the whole document.
PDF_DIR = Path(os.environ.get("JOBPILOT_PDF_DIR", "~/Downloads/jobpilot")).expanduser()

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}
# Reads the API but writes a local file, which it overwrites on a repeat call.
SAVES_FILE = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}

_PAGE = re.compile(rb"/Type\s*/Page(?!s)")

mcp = FastMCP(
    "jobpilot",
    instructions=(
        "Read-only access to your own JobPilot jobs, matches, applications and resumes. "
        "resume_pdf saves a compiled PDF locally and returns its path."
    ),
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
    """Search stored jobs; every keyword must be a whole word (or its plural) in the description or tech stack. Returns total and one page."""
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


@mcp.tool(annotations=READ_ONLY)
async def templates_list() -> dict[str, Any]:
    """The resume templates you can render into: id, name and style of each."""
    templates = await client.list_templates()
    return {"total": len(templates), "items": templates}


@mcp.tool(annotations=READ_ONLY)
async def resume_render(template_id: str) -> dict[str, Any]:
    """Your profile rendered into one template, as LaTeX source. Nothing is saved."""
    return await client.render_template(template_id)


@mcp.tool(annotations=READ_ONLY)
async def resume_get(job_id: str) -> dict[str, Any]:
    """The tailored resume for a job: its LaTeX, the keywords it took in and declined, and its version."""
    return await client.get_resume(job_id)


@mcp.tool(annotations=SAVES_FILE)
async def resume_pdf(job_id: str | None = None) -> dict[str, Any]:
    """Compile a resume to PDF and save it locally: the tailored one for job_id, or your base resume without it. Returns the file path and page count."""
    pdf, filename = await client.resume_pdf(job_id)
    # `.name` keeps a server-supplied filename from pointing outside the folder.
    path = PDF_DIR / Path(filename or f"resume-{job_id or 'base'}.pdf").name
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf)
    return {"path": str(path), "pages": len(_PAGE.findall(pdf)), "bytes": len(pdf)}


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
