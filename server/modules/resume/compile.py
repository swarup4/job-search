"""Compiling a resume `.tex` to PDF — the one place this server shells out.

FR-4.4 said `.tex` only; this is that decision reversed for the download button, and
nothing else in the pipeline gained a PDF. The compiler is external, so its absence
is a 503 rather than a crash.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from config.errors import DomainError, Invalid

# BasicTeX installs here, and a server started outside a login shell will not have
# it on PATH.
TEXBIN = "/Library/TeX/texbin"


class CompilerMissing(DomainError):
    status = 503

    def __init__(self) -> None:
        super().__init__(
            "pdflatex is not installed — `brew install --cask basictex`, "
            "or point PDFLATEX_BIN at it"
        )


class CompileFailed(Invalid):
    """The document reached pdflatex and pdflatex refused it."""


def _binary() -> str:
    configured = os.environ.get("PDFLATEX_BIN")
    if configured:
        return configured
    found = shutil.which("pdflatex") or shutil.which("pdflatex", path=TEXBIN)
    if found is None:
        raise CompilerMissing()
    return found


def _first_error(log: str) -> str:
    """pdflatex announces the failure on a line opening with `!`; the two that
    follow carry the line number and the offending source."""
    lines = log.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("!"):
            return " ".join(part.strip() for part in lines[index : index + 3] if part.strip())
    return "pdflatex produced no PDF"


# TeX Live 2026 dropped `openin_any`, so a template could `\input` any file on the machine
# into its PDF. macOS enforces it instead: read TeX and the system, write the workspace.
_SANDBOX = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(deny file-read-data)
(allow file-read-data
  (literal "/") (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share") (subpath "/dev")
  (subpath "/Library/TeX") (subpath (param "TEX")))
(allow file-write* (subpath "/dev"))
(allow file-read-data file-write* (subpath (param "WORK")))
"""


def _sandboxed(binary: str, folder: Path) -> list[str]:
    """shortcut: macOS only; elsewhere `openin_any` still guards TeX Live before 2026."""
    if sys.platform != "darwin":
        return [binary]
    # <root>/bin/<platform>/pdftex
    root = Path(binary).resolve().parents[2]
    paths = ["-D", f"TEX={root}", "-D", f"WORK={folder.resolve()}"]
    return ["/usr/bin/sandbox-exec", *paths, "-p", _SANDBOX, binary]


async def to_pdf(source: str) -> bytes:
    binary = _binary()
    limit = float(os.environ.get("PDFLATEX_TIMEOUT_SECONDS", "30"))

    with tempfile.TemporaryDirectory(prefix="jobpilot-tex-") as workspace:
        folder = Path(workspace)
        (folder / "resume.tex").write_text(source, encoding="utf-8")

        process = await asyncio.create_subprocess_exec(
            *_sandboxed(binary, folder),
            "-interaction=nonstopmode",
            "-halt-on-error",
            # A template is LaTeX somebody uploaded. `\write18` would make it shell
            # somebody uploaded, so it is refused explicitly rather than by default.
            "-no-shell-escape",
            "resume.tex",
            cwd=folder,
            # The same guard for TeX Live before 2026: no absolute paths, no `..`.
            env={**os.environ, "openin_any": "p"},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )

        try:
            output, _ = await asyncio.wait_for(process.communicate(), limit)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise CompileFailed(f"pdflatex did not finish within {limit:.0f}s") from None

        pdf = folder / "resume.pdf"
        if process.returncode != 0 or not pdf.is_file():
            raise CompileFailed(_first_error(output.decode(errors="replace")))
        return pdf.read_bytes()


def pdf_filename(name: str) -> str:
    """A download name, not an identifier — mirrors `template.service.tex_filename`."""
    safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "resume"
    return f"{safe}.pdf"
