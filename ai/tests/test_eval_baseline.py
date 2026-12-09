"""P10-11 — the baseline report, with the server faked."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from eval import baseline

SUMMARY: dict[str, Any] = {
    "since": None,
    "runId": "run1",
    "calls": 5,
    "promptTokens": 9_000,
    "cachedTokens": 1_000,
    "completionTokens": 1_500,
    "steps": [
        {
            "step": "BriefDraft",
            "model": "qwen3.5:9b",
            "promptVersion": 3,
            "calls": 3,
            "retries": 1,
            "promptTokens": 6_000,
            "cachedTokens": 1_000,
            "completionTokens": 900,
            "averageElapsedMs": 20_000,
        },
        {
            "step": "Comparison",
            "model": "qwen3.5:9b",
            "promptVersion": None,
            "calls": 2,
            "retries": 0,
            "promptTokens": 3_000,
            "cachedTokens": 0,
            "completionTokens": 600,
            "averageElapsedMs": 10_000,
        },
    ],
}

HOST = {
    "os": "macOS-27",
    "chip": "Apple M3",
    "cores": 8,
    "memoryGb": 16,
    "llmBaseUrl": "http://localhost:11434/v1",
    "llmModel": "qwen3.5:9b",
    "numCtx": 16_384,
    "thinkingDisabled": True,
}


def test_the_table_has_a_row_per_step_and_totals_per_posting() -> None:
    table = baseline.render(SUMMARY, 2, HOST, "2026-12-09 10:00 UTC")

    assert "| BriefDraft | `qwen3.5:9b` | 3 | 3 | 1 | 6,000 | 1,000 | 900 | 20.0 | 60 |" in table
    assert "| Comparison | `qwen3.5:9b` | — | 2 | 0 | 3,000 | 0 | 600 | 10.0 | 20 |" in table
    assert "| **All** | | | **5** | **1** | **9,000** | **1,000** | **1,500** | | **80** |" in table
    assert (
        "**Per posting:** 2.5 calls, 4,500.0 prompt tokens, 750.0 completion tokens, "
        "0.5 retries, 40.0 s of model time." in table
    )
    assert "Apple M3, 8 cores, 16 GB" in table
    assert "thinking off" in table


def test_the_machine_names_the_configured_model() -> None:
    host = baseline.machine()

    assert host["llmModel"] == baseline.llm.LLM_MODEL
    assert host["cores"] >= 1
    assert host["memoryGb"] >= 1
    assert host["chip"]


def test_main_writes_the_table_and_its_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str]] = []

    async def summary(run_id: str, token: str) -> dict[str, Any]:
        asked.append((run_id, token))
        return SUMMARY

    monkeypatch.setenv("JOBPILOT_PAT", "jp_pat_abc")
    monkeypatch.setattr(baseline, "fetch", summary)
    monkeypatch.setattr(baseline, "machine", lambda: HOST)
    out = tmp_path / "baseline.md"

    assert baseline.main(["--run", "run1", "--postings", "2", "--out", str(out)]) == 0

    assert asked == [("run1", "jp_pat_abc")]
    assert "| BriefDraft |" in out.read_text(encoding="utf-8")
    saved = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    assert saved["postings"] == 2
    assert saved["summary"] == SUMMARY
    assert saved["machine"] == HOST


def test_main_refuses_a_session_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JOBPILOT_PAT", "eyJhbGciOi")

    with pytest.raises(SystemExit, match="personal access token"):
        baseline.main(["--run", "run1", "--postings", "2", "--out", str(tmp_path / "b.md")])


def test_main_refuses_a_run_with_no_calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    async def empty(run_id: str, token: str) -> dict[str, Any]:
        return {**SUMMARY, "calls": 0, "steps": []}

    monkeypatch.setenv("JOBPILOT_PAT", "jp_pat_abc")
    monkeypatch.setattr(baseline, "fetch", empty)
    out = tmp_path / "b.md"

    with pytest.raises(SystemExit, match="no model calls"):
        baseline.main(["--run", "run1", "--postings", "2", "--out", str(out)])
    assert not out.exists()
