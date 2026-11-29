"""The layout check on a compiled resume: does it run longer than the base resume it was
tailored from, and does any section heading sit alone at the foot of a page?

Read from the PDF's own text layer (pypdf), so it checks what a reader and an ATS see,
not the `.tex`. The target is the base resume's page count: no per-template setting
exists, and a tailored resume coming out longer than its base is the failure that matters.
"""

from __future__ import annotations

import io
import re

from pypdf import PdfReader

from modules.resume.models import LayoutReport

# Section headings resumes use. Matched against a page's last line, whole and alone.
HEADINGS = {
    "summary", "profile", "professional summary", "about", "objective",
    "experience", "work experience", "professional experience", "employment",
    "employment history", "projects", "key projects", "education", "skills",
    "technical skills", "core skills", "certifications", "certificates",
    "achievements", "awards", "publications", "languages", "interests",
}  # fmt: skip
_NOT_LETTERS = re.compile(r"[^a-z ]+")
# A footer's page number — "1", "Page 1", "1 / 2", "Page 1 of 2" — is not the page's text.
_PAGE_NUMBER = re.compile(r"^(page\s*)?\d+(\s*(/|of)\s*\d+)?$", re.IGNORECASE)


def page_texts(pdf: bytes) -> list[str]:
    return [page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages]


def analyse(pages: list[str], target_pages: int | None) -> LayoutReport:
    """Every page but the last is checked for a heading as its final line: the section
    it introduces starts on the next page, which reads as a mistake."""
    stranded = []
    for number, text in enumerate(pages[:-1], start=1):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        while lines and _PAGE_NUMBER.match(lines[-1]):
            lines.pop()
        if lines and _is_heading(lines[-1]):
            stranded.append(f"{lines[-1]} (page {number})")
    over = target_pages is not None and len(pages) > target_pages
    return LayoutReport(
        pages=len(pages),
        targetPages=target_pages,
        overTarget=over,
        strandedHeadings=stranded,
        ok=not over and not stranded,
    )


def _is_heading(line: str) -> bool:
    words = " ".join(_NOT_LETTERS.sub(" ", line.lower()).split())
    return words in HEADINGS


if __name__ == "__main__":
    print(analyse(["Jane Doe\nLead Engineer\nExperience", "Acme 2020 – now\nEducation\nIIT"], 1))
