"""The layout check on a compiled resume: does it run longer than the base resume it was
tailored from, does any section heading sit alone at the foot of a page, and did the
contact details and every selected keyword survive into the text?

Read from the PDF's own text layer (pypdf), so it checks what a reader and an ATS see,
not the `.tex`. The target is the base resume's page count: no per-template setting
exists, and a tailored resume coming out longer than its base is the failure that matters.
"""

from __future__ import annotations

import io
import re
import unicodedata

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
# LaTeX hyphenates at line ends, so "Kubernetes" can come out as "Kuber-\nnetes".
_LINE_END_HYPHEN = re.compile(r"(\w)-[ \t]*\n\s*(\w)")
_NOT_DIGITS = re.compile(r"\D+")
_PHONE = re.compile(r"^\+?[\d\s().-]{7,}$")
_SPACE = re.compile(r"\s+")


def page_texts(pdf: bytes) -> list[str]:
    return [page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages]


def analyse(
    pages: list[str],
    target_pages: int | None,
    contacts: list[str] | None = None,
    keywords: list[str] | None = None,
) -> LayoutReport:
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
    text = "\n".join(pages)
    lost_contacts = [value for value in contacts or [] if not _has_contact(text, value)]
    lost_keywords = [label for label in keywords or [] if not _has_keyword(text, label)]
    return LayoutReport(
        pages=len(pages),
        targetPages=target_pages,
        overTarget=over,
        strandedHeadings=stranded,
        missingContacts=lost_contacts,
        missingKeywords=lost_keywords,
        ok=not over and not stranded and not lost_contacts and not lost_keywords,
    )


def _plain(text: str) -> str:
    # NFKC folds the "fi"/"fl" ligatures pdflatex emits back into letters.
    return unicodedata.normalize("NFKC", text).lower()


def _has_contact(text: str, value: str) -> bool:
    """Spacing is ignored: a URL or an address wrapped across two lines is still there.
    A phone number is compared on its digits alone, so "+91 98450 12345" matches
    "+91-9845012345"."""
    if _PHONE.match(value):
        return _NOT_DIGITS.sub("", value) in _NOT_DIGITS.sub("", text)
    return _SPACE.sub("", _plain(value)) in _SPACE.sub("", _plain(text))


def _has_keyword(text: str, label: str) -> bool:
    """A whole-word match, so "Go" is not found inside "Google". A line-end hyphen is tried
    both ways, kept and dropped: "event-\ndriven" needs one and "Kuber-\nnetes" the other."""
    words = _plain(label).split()
    if not words:
        return True
    pattern = re.compile(
        r"(?<![a-z0-9])" + r"\s*".join(re.escape(word) for word in words) + r"(?![a-z0-9])"
    )
    plain = _plain(text)
    kept, joined = _LINE_END_HYPHEN.sub(r"\1-\2", plain), _LINE_END_HYPHEN.sub(r"\1\2", plain)
    return bool(pattern.search(kept) or pattern.search(joined))


def _is_heading(line: str) -> bool:
    words = " ".join(_NOT_LETTERS.sub(" ", line.lower()).split())
    return words in HEADINGS


if __name__ == "__main__":
    pages = ["Jane Doe\njane@x.io\nExperience", "Acme 2020 – now, Kuber-\nnetes\nEducation\nIIT"]
    print(analyse(pages, 1, ["Jane Doe", "jane@x.io"], ["Kubernetes", "Terraform"]))
