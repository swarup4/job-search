"""The jobpilot MCP server's input schemas — the contract a local model calls against —
and the paging bounds every list tool keeps. Tool names, annotations and each tool's
pass-through are in test_mcp_server.py."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import Client

from mcp_servers.jobpilot_api import client, server

REQUIRED: dict[str, list[str]] = {
    "job_search": [],
    "job_get": ["job_id"],
    "match_get": ["job_id"],
    "shortlist": [],
    "applications": [],
    "status": [],
    "profile_get": [],
    "templates_list": [],
    "resume_render": ["template_id"],
    "resume_get": ["job_id"],
    "resume_pdf": [],
}


async def schemas() -> dict[str, dict[str, Any]]:
    async with Client(server.mcp) as mcp:
        return {tool.name: tool.input_schema for tool in await mcp.list_tools()}


async def test_every_tool_names_exactly_its_required_arguments() -> None:
    found = await schemas()

    assert {name: sorted(schema.get("required", [])) for name, schema in found.items()} == REQUIRED


async def test_no_tool_accepts_an_argument_it_does_not_declare() -> None:
    """A model inventing a parameter gets an error, not a silently ignored filter."""
    assert all(schema["additionalProperties"] is False for schema in (await schemas()).values())


async def test_an_undeclared_argument_is_refused() -> None:
    async with Client(server.mcp) as mcp:
        result = await mcp.call_tool("status", {"verbose": True}, raise_on_error=False)
    assert result.is_error


async def test_a_missing_required_argument_is_refused() -> None:
    async with Client(server.mcp) as mcp:
        result = await mcp.call_tool("job_get", {}, raise_on_error=False)
    assert result.is_error


async def test_stage_is_one_of_the_three_tracker_columns() -> None:
    stage = (await schemas())["applications"]["properties"]["stage"]

    [enum] = [option for option in stage["anyOf"] if "enum" in option]
    assert enum["enum"] == ["shortlisted", "staged", "submitted"]
    assert stage["default"] is None


async def test_a_stage_outside_the_three_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_tracker() -> dict[str, Any]:
        raise AssertionError("the server must not be asked")

    monkeypatch.setattr(client, "get_tracker", get_tracker)
    async with Client(server.mcp) as mcp:
        result = await mcp.call_tool("applications", {"stage": "rejected"}, raise_on_error=False)
    assert result.is_error


@pytest.mark.parametrize(
    ("tool", "limit"), [("job_search", 10), ("shortlist", 20), ("applications", 20)]
)
async def test_list_tools_default_to_a_small_first_page(tool: str, limit: int) -> None:
    properties = (await schemas())[tool]["properties"]
    assert (properties["limit"]["default"], properties["skip"]["default"]) == (limit, 0)


# --- paging bounds -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("limit", "skip", "window"),
    [(0, 0, (0, 1)), (-5, 0, (0, 1)), (500, 0, (0, server.MAX_LIMIT)), (3, -10, (0, 3)),
     (5, 98, (98, 100))],
    ids=["zero-limit", "negative-limit", "over-max", "negative-skip", "past-the-end"],
)  # fmt: skip
def test_a_page_is_kept_inside_its_bounds(limit: int, skip: int, window: tuple[int, int]) -> None:
    rows = [{"id": str(n)} for n in range(100)]

    page = server._page(rows, limit, skip)

    assert page["total"] == 100
    assert page["skip"] == window[0]
    assert [row["id"] for row in page["items"]] == [str(n) for n in range(*window)]


async def test_job_search_keeps_its_page_inside_the_bounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[dict[str, Any]] = []

    async def search_jobs(filters: dict[str, Any]) -> dict[str, Any]:
        sent.append(filters)
        return {"total": 0, "jobs": []}

    monkeypatch.setattr(client, "search_jobs", search_jobs)
    async with Client(server.mcp) as mcp:
        await mcp.call_tool("job_search", {"limit": 0, "skip": -3, "posted_within_days": 7})

    assert sent == [{"keywords": [], "postedWithin": 7, "limit": 1, "skip": 0}]


# --- starting the server ---------------------------------------------------------------


def test_a_personal_token_is_set_before_the_server_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    order: list[str] = []
    monkeypatch.setenv("JOBPILOT_PAT", "  jp_pat_abc123  ")
    monkeypatch.setattr(client, "set_token", lambda token: order.append(f"token {token}"))
    monkeypatch.setattr(server.mcp, "run", lambda *a, **k: order.append("run"))

    server.main()

    assert order == ["token jp_pat_abc123", "run"]
