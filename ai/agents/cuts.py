"""Relevance-ranked cuts for a tailored resume that runs over its page target.

Each bullet (`\\item` line) of the tailored `.tex` is scored by embedding similarity to
the job's requirements; the least relevant are offered first. Nothing is cut until the
user ticks it, and a bullet carrying a keyword they ticked is never offered: removing it
would undo the choice that produced the resume.

Applying a cut only deletes lines, so it can never add a word; the new version is
stored through the same server route as tailoring, which re-checks the keyword gate.
"""

from __future__ import annotations

import asyncio
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agents.evidence import flatten, occurrences
from agents.tailoring import TAILOR_VERSION
from config.paths import TAILORED_DIR
from mcp_servers import jobpilot_api
from rag import Embeddings, cosine

MAX_SUGGESTIONS = 8

_ITEM = re.compile(r"^\s*\\item\b\s*(.*)$")
_COMMAND_WITH_ARG = re.compile(r"\\[a-zA-Z]+\*?\{([^{}]*)\}")
_COMMAND = re.compile(r"\\[a-zA-Z]+\*?")
# What `_tex` escapes: `C\#`, `R\&D` and `scikit\_learn` must read as the ticked keyword.
_ESCAPED = re.compile(r"\\([#&_$%{}])")


class CutRefused(ValueError):
    """A requested line is not a bullet of the resume, or carries a ticked keyword."""


def plain(line: str) -> str:
    """A bullet's words without its LaTeX: `\\textbf{RAG}` reads as "RAG"."""
    found = _ITEM.match(line)
    text = _ESCAPED.sub(r"\1", found[1] if found else line)
    for _ in range(3):  # nested commands, innermost first
        text = _COMMAND_WITH_ARG.sub(r"\1", text)
    text = _COMMAND.sub("", text).replace("{", "").replace("}", "")
    return " ".join(text.split())


def _protected(text: str, ticked: list[str]) -> bool:
    flat = flatten(text)
    return any(occurrences(keyword, flat) for keyword in ticked)


async def suggest_cuts(job_id: str, limit: int = MAX_SUGGESTIONS) -> list[dict[str, Any]]:
    """The bullets least related to the job, least first, as `{line, text, relevance}`."""
    resume = await jobpilot_api.get_resume(job_id)
    match = await jobpilot_api.get_match(job_id)
    ticked = resume.get("incorporated", [])
    requirements = [
        item["label"] for item in [*match.get("present", []), *match.get("missing", [])]
    ]

    bullets = [
        (line, plain(line))
        for line in resume["tex"].splitlines()
        if _ITEM.match(line) and plain(line) and not _protected(plain(line), ticked)
    ]
    if not bullets or not requirements:
        return []

    vectors = await Embeddings().embed([*requirements, *(text for _, text in bullets)])
    wanted, found = vectors[: len(requirements)], vectors[len(requirements) :]
    scored = [
        {
            "line": line,
            "text": text,
            "relevance": round(max(cosine(vector, need) for need in wanted), 3),
        }
        for (line, text), vector in zip(bullets, found, strict=True)
    ]
    return sorted(scored, key=lambda row: row["relevance"])[:limit]


async def apply_cuts(job_id: str, lines: list[str]) -> dict[str, Any]:
    """Store a new version without the given bullet lines."""
    resume = await jobpilot_api.get_resume(job_id)
    ticked = resume.get("incorporated", [])
    kept = resume["tex"].splitlines()

    for line in lines:
        if line not in kept or not _ITEM.match(line):
            raise CutRefused("that line is not a bullet of this resume")
        if _protected(plain(line), ticked):
            raise CutRefused("that bullet carries a keyword you chose, so it is not cut")
        kept.remove(line)

    tex = "\n".join(kept) + ("\n" if resume["tex"].endswith("\n") else "")
    return await jobpilot_api.store_resume(
        {
            "jobId": job_id,
            "filePath": str(_write(job_id, tex)),
            "tex": tex,
            "incorporated": ticked,
            "declined": resume.get("declined", []),
            "changes": _carried(resume.get("changes", []), kept),
            "promptVersion": TAILOR_VERSION,
        }
    )


def _carried(changes: list[dict[str, Any]], lines: list[str]) -> list[dict[str, Any]]:
    """The tailoring changes still in the resume, at their new line numbers."""
    carried = []
    for change in changes:
        if change["text"] in lines:
            carried.append({**change, "lineNo": lines.index(change["text"]) + 1})
    return carried


def _write(job_id: str, tex: str) -> Path:
    TAILORED_DIR.mkdir(parents=True, exist_ok=True)
    path = TAILORED_DIR / f"{job_id}-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-cut.tex"
    path.write_text(tex, encoding="utf-8")
    return path


if __name__ == "__main__":
    print(plain(r"  \item Built a \textbf{RAG} pipeline over \emph{40k} articles, 30\% faster"))
    if len(sys.argv) == 3:
        jobpilot_api.set_token(sys.argv[1])
        print(asyncio.run(suggest_cuts(sys.argv[2])))
