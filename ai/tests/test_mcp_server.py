"""The jobpilot MCP server: its tool list, what each tool calls, and its refusals."""

from __future__ import annotations

from typing import Any

import pytest
from fastmcp import Client

from mcp_servers.jobpilot_api import client, server

TOOLS = {"job_search", "job_get", "match_get", "shortlist", "applications", "status", "profile_get"}


def _rows(count: int) -> list[dict[str, Any]]:
    return [{"id": str(index)} for index in range(count)]


async def _call(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    async with Client(server.mcp) as mcp:
        result = await mcp.call_tool(name, arguments or {})
    assert not result.is_error
    return result.structured_content


async def _error(name: str) -> str:
    async with Client(server.mcp) as mcp:
        result = await mcp.call_tool(name, {}, raise_on_error=False)
    assert result.is_error
    return result.content[0].text


async def test_lists_exactly_the_read_tools() -> None:
    async with Client(server.mcp) as mcp:
        tools = await mcp.list_tools()
    assert {tool.name for tool in tools} == TOOLS
    assert all(tool.annotations.read_only_hint for tool in tools)
    assert all(tool.description for tool in tools)


async def test_job_search_sends_only_the_filters_given(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, Any]] = []

    async def search_jobs(filters: dict[str, Any]) -> dict[str, Any]:
        sent.append(filters)
        return {"indexed": 9, "total": 1, "jobs": [{"id": "j1"}]}

    monkeypatch.setattr(client, "search_jobs", search_jobs)
    body = await _call("job_search", {"keywords": ["Kubernetes"], "limit": 500})

    assert sent == [{"keywords": ["Kubernetes"], "limit": server.MAX_LIMIT, "skip": 0}]
    assert body["total"] == 1


async def test_job_and_match_tools_pass_the_id(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_job_details(job_id: str) -> dict[str, Any]:
        return {"id": job_id, "kind": "job"}

    async def get_match(job_id: str) -> dict[str, Any]:
        return {"jobId": job_id, "score": 72}

    monkeypatch.setattr(client, "get_job_details", get_job_details)
    monkeypatch.setattr(client, "get_match", get_match)

    assert (await _call("job_get", {"job_id": "abc"}))["id"] == "abc"
    assert (await _call("match_get", {"job_id": "abc"}))["score"] == 72


async def test_shortlist_is_paged_with_a_total(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_shortlist() -> list[dict[str, Any]]:
        return _rows(30)

    monkeypatch.setattr(client, "get_shortlist", get_shortlist)
    body = await _call("shortlist", {"limit": 10, "skip": 20})

    assert body["total"] == 30
    assert [row["id"] for row in body["items"]] == [str(index) for index in range(20, 30)]


async def test_applications_by_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_tracker() -> dict[str, Any]:
        return {"shortlisted": _rows(3), "staged": _rows(1), "submitted": _rows(2)}

    monkeypatch.setattr(client, "get_tracker", get_tracker)

    everything = await _call("applications")
    assert {name: page["total"] for name, page in everything.items()} == {
        "shortlisted": 3,
        "staged": 1,
        "submitted": 2,
    }
    assert list(await _call("applications", {"stage": "submitted"})) == ["submitted"]


async def test_status_and_profile_pass_through(monkeypatch: pytest.MonkeyPatch) -> None:
    async def get_status() -> dict[str, Any]:
        return {"badges": {"shortlisted": 4}}

    async def get_profile() -> dict[str, Any]:
        return {"skills": ["LangGraph"]}

    monkeypatch.setattr(client, "get_status", get_status)
    monkeypatch.setattr(client, "get_profile", get_profile)

    assert (await _call("status"))["badges"]["shortlisted"] == 4
    assert (await _call("profile_get"))["skills"] == ["LangGraph"]


async def test_a_refusal_reaches_the_model_with_its_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def refused(method: str, path: str, **_: Any) -> Any:
        raise client.JobPilotApiError(401, "token is invalid or has been revoked")

    monkeypatch.setattr(client, "_request", refused)

    assert "token is invalid or has been revoked" in await _error("status")


def test_refuses_to_start_without_a_personal_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JOBPILOT_PAT", raising=False)
    with pytest.raises(SystemExit, match="JOBPILOT_PAT"):
        server.main()

    monkeypatch.setenv("JOBPILOT_PAT", "eyJhbGciOiJIUzI1NiJ9.a-session-jwt")
    with pytest.raises(SystemExit, match="JOBPILOT_PAT"):
        server.main()
