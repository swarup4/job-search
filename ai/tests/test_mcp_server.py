"""The jobpilot MCP server: its tool list, what each tool calls, and its refusals."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from fastmcp import Client

from mcp_servers.jobpilot_api import client, server

READ_TOOLS = {
    "job_search",
    "job_get",
    "match_get",
    "shortlist",
    "applications",
    "status",
    "profile_get",
    "templates_list",
    "resume_render",
    "resume_get",
}
PDF = b"%PDF-1.5\n1 0 obj << /Type /Pages /Count 2 >>\n2 0 obj << /Type /Page >>\n3 0 obj << /Type/Page >>"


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


async def test_lists_the_tools_with_honest_annotations() -> None:
    async with Client(server.mcp) as mcp:
        tools = {tool.name: tool for tool in await mcp.list_tools()}
    assert set(tools) == READ_TOOLS | {"resume_pdf"}
    assert all(tools[name].annotations.read_only_hint for name in READ_TOOLS)
    # It writes a local file, so it must not claim to be read-only.
    assert tools["resume_pdf"].annotations.read_only_hint is False
    assert tools["resume_pdf"].annotations.destructive_hint is False
    assert all(tool.description for tool in tools.values())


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


async def test_resume_tools_pass_through(monkeypatch: pytest.MonkeyPatch) -> None:
    async def list_templates() -> list[dict[str, Any]]:
        return [{"id": "t1", "name": "Classic"}, {"id": "t2", "name": "Modern"}]

    async def render_template(template_id: str) -> dict[str, Any]:
        return {"id": template_id, "tex": "\\documentclass{article}"}

    async def get_resume(job_id: str) -> dict[str, Any]:
        return {"jobId": job_id, "incorporated": ["LangGraph"], "version": 2}

    monkeypatch.setattr(client, "list_templates", list_templates)
    monkeypatch.setattr(client, "render_template", render_template)
    monkeypatch.setattr(client, "get_resume", get_resume)

    assert (await _call("templates_list"))["total"] == 2
    assert (await _call("resume_render", {"template_id": "t2"}))["id"] == "t2"
    assert (await _call("resume_get", {"job_id": "j1"}))["incorporated"] == ["LangGraph"]


async def test_resume_pdf_saves_the_file_and_returns_its_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    asked: list[str | None] = []

    async def resume_pdf(job_id: str | None = None) -> tuple[bytes, str | None]:
        asked.append(job_id)
        return PDF, "acme-genai-engineer.pdf"

    monkeypatch.setattr(client, "resume_pdf", resume_pdf)
    monkeypatch.setattr(server, "PDF_DIR", tmp_path / "pdfs")

    body = await _call("resume_pdf", {"job_id": "j1"})

    assert asked == ["j1"]
    assert body["path"] == str(tmp_path / "pdfs" / "acme-genai-engineer.pdf")
    assert Path(body["path"]).read_bytes() == PDF
    assert body["pages"] == 2


async def test_resume_pdf_without_a_job_is_the_base_resume(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def resume_pdf(job_id: str | None = None) -> tuple[bytes, str | None]:
        assert job_id is None
        return PDF, None

    monkeypatch.setattr(client, "resume_pdf", resume_pdf)
    monkeypatch.setattr(server, "PDF_DIR", tmp_path)

    assert (await _call("resume_pdf"))["path"] == str(tmp_path / "resume-base.pdf")


async def test_resume_pdf_keeps_a_server_filename_inside_its_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def resume_pdf(job_id: str | None = None) -> tuple[bytes, str | None]:
        return PDF, "../../escape.pdf"

    monkeypatch.setattr(client, "resume_pdf", resume_pdf)
    monkeypatch.setattr(server, "PDF_DIR", tmp_path / "pdfs")

    body = await _call("resume_pdf", {"job_id": "j1"})
    assert body["path"] == str(tmp_path / "pdfs" / "escape.pdf")
    assert not (tmp_path / "escape.pdf").exists()


async def test_a_failed_compile_reaches_the_model_with_pdflatexs_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async def resume_pdf(job_id: str | None = None) -> tuple[bytes, str | None]:
        raise client.JobPilotApiError(422, "! Undefined control sequence. l.42 \\badmacro")

    monkeypatch.setattr(client, "resume_pdf", resume_pdf)
    monkeypatch.setattr(server, "PDF_DIR", tmp_path)

    async with Client(server.mcp) as mcp:
        result = await mcp.call_tool("resume_pdf", {"job_id": "j1"}, raise_on_error=False)
    assert result.is_error
    assert "Undefined control sequence" in result.content[0].text
    assert list(tmp_path.iterdir()) == []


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


async def test_client_reads_the_pdf_filename_from_the_server(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths: list[str] = []

    async def send(method: str, path: str, timeout: float, **_: Any) -> httpx.Response:
        paths.append(path)
        headers = {"content-disposition": 'attachment; filename="acme.pdf"'} if "j1" in path else {}
        return httpx.Response(200, content=PDF, headers=headers)

    monkeypatch.setattr(client, "_send", send)

    assert await client.resume_pdf("j1") == (PDF, "acme.pdf")
    assert await client.resume_pdf() == (PDF, None)
    assert paths == ["/resume/pdf/j1", "/resume/base/pdf"]


@pytest.mark.parametrize(
    ("rows", "stored"),
    [([], False), ([{"id": "d1", "jobId": None}], False), ([{"id": "d1", "jobId": "j1"}], True)],
)
async def test_only_a_linked_description_counts_as_stored(
    monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, Any]], stored: bool
) -> None:
    """An unlinked one is a run that died mid-write: the board is fetched again to link it."""

    async def listed(method: str, path: str, **kwargs: Any) -> list[dict[str, Any]]:
        return rows

    monkeypatch.setattr(client, "_request", listed)
    assert await client.description_stored("https://acme.example/job/1") is stored
