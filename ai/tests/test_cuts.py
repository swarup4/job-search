"""Relevance-ranked cuts: least related bullets first, ticked keywords never offered,
and applying a cut only removes lines."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from agents import cuts
from agents.cuts import CutRefused, apply_cuts, suggest_cuts

LINES = [
    r"\begin{itemize}",
    r"  \item Built a \textbf{RAG} pipeline over 40k articles",
    r"  \item Organised the office football league",
    r"  \item Shipped LangGraph agents to production",
    r"  \item Mentored two interns",
    r"\end{itemize}",
]
TEX = "\n".join(LINES)
LEAGUE = r"  \item Organised the office football league"
INTERNS = r"  \item Mentored two interns"


class Api:
    def __init__(self) -> None:
        self.stored: dict[str, Any] | None = None

    async def get_resume(self, job_id: str) -> dict[str, Any]:
        return {
            "tex": TEX,
            "incorporated": ["LangGraph"],
            "declined": ["Kubernetes"],
            "changes": [{"lineNo": 4, "text": r"  \item Shipped LangGraph agents to production"}],
        }

    async def get_match(self, job_id: str) -> dict[str, Any]:
        return {"present": [{"label": "RAG"}], "missing": [{"label": "Agents"}]}

    async def store_resume(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.stored = payload
        return payload


class Embeddings:
    """Requirements point one way; a bullet points the same way the more job words it has."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        words = ("rag", "agents", "pipeline", "production")
        return [
            [1.0, 0.0]
            if t in ("RAG", "Agents")
            else [sum(w in t.lower() for w in words) + 0.01, 1.0]
            for t in texts
        ]


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Api:
    fake = Api()
    monkeypatch.setattr(cuts, "jobpilot_api", fake)
    monkeypatch.setattr(cuts, "Embeddings", Embeddings)
    monkeypatch.setattr(cuts, "TAILORED_DIR", tmp_path)
    return fake


async def test_the_least_related_bullets_come_first(api: Api) -> None:
    offered = await suggest_cuts("j1")

    assert [row["text"] for row in offered][:2] == [
        "Organised the office football league",
        "Mentored two interns",
    ]
    assert offered[0]["relevance"] <= offered[-1]["relevance"]


async def test_a_bullet_carrying_a_ticked_keyword_is_never_offered(api: Api) -> None:
    offered = await suggest_cuts("j1")
    assert not any("LangGraph" in row["text"] for row in offered)


@pytest.mark.parametrize(
    ("line", "text"),
    [
        (r"  \item Wrote \textbf{C\#} services", "Wrote C# services"),
        (r"  \item Led R\&D on scikit\_learn models", "Led R&D on scikit_learn models"),
        (r"  \item Cut costs by 30\% and \$2M", "Cut costs by 30% and $2M"),
    ],
)
def test_escaped_characters_read_as_written(line: str, text: str) -> None:
    assert cuts.plain(line) == text


async def test_a_bullet_with_a_ticked_escaped_keyword_is_never_offered(
    api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    sharp = r"  \item Wrote C\# services for billing"
    monkeypatch.setattr(cuts.jobpilot_api, "get_resume", _resume_with(sharp, ["C#"]))

    offered = await suggest_cuts("j1")

    assert offered and sharp not in [row["line"] for row in offered]


def _resume_with(line: str, ticked: list[str]):
    async def get_resume(job_id: str) -> dict[str, Any]:
        return {"tex": TEX.replace(LEAGUE, line), "incorporated": ticked}

    return get_resume


async def test_applying_cuts_removes_only_those_lines(api: Api) -> None:
    await apply_cuts("j1", [LEAGUE, INTERNS])

    stored = api.stored
    assert LEAGUE not in stored["tex"] and INTERNS not in stored["tex"]
    assert stored["tex"].count(r"\item") == 2
    assert (stored["incorporated"], stored["declined"]) == (["LangGraph"], ["Kubernetes"])
    # The tailoring change moved up a line with the cut above it.
    assert stored["changes"] == [
        {"lineNo": 3, "text": r"  \item Shipped LangGraph agents to production"}
    ]
    assert Path(stored["filePath"]).read_text(encoding="utf-8") == stored["tex"]


@pytest.mark.parametrize(
    "line",
    [r"  \item Shipped LangGraph agents to production", r"\begin{itemize}", r"  \item Not in it"],
)
async def test_a_protected_or_unknown_line_is_refused(api: Api, line: str) -> None:
    with pytest.raises(CutRefused):
        await apply_cuts("j1", [line])
    assert api.stored is None
