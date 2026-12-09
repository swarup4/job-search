"""The layout check: a tailored resume longer than its base, or a heading stranded at the
foot of a page, is reported rather than shipped."""

from __future__ import annotations

import shutil

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.match import Match
from modules.match.models import KeywordReview, MissingKeyword, ReviewState
from modules.resume import BaseResume, TailoredResume
from modules.resume.compile import TEXBIN
from modules.resume.layout import analyse
from tests.test_board import user_id
from tests.test_search import add_job

HAS_TEX = bool(shutil.which("pdflatex") or shutil.which("pdflatex", path=TEXBIN))


def test_a_resume_within_its_target_with_no_stranded_heading_is_ok() -> None:
    report = analyse(["Jane Doe\nExperience\nAcme", "Education\nIIT Bombay"], 2)
    assert report.ok and report.pages == 2 and not report.strandedHeadings


def test_a_page_ending_on_a_heading_is_reported() -> None:
    report = analyse(["Jane Doe\nAcme 2020 – now\nEDUCATION:", "IIT Bombay"], 2)
    assert report.strandedHeadings == ["EDUCATION: (page 1)"] and not report.ok


def test_a_footer_page_number_does_not_hide_a_stranded_heading() -> None:
    report = analyse(["Jane Doe\nProjects\nPage 1 of 2", "Search agent"], 2)
    assert report.strandedHeadings == ["Projects (page 1)"]


def test_a_resume_longer_than_its_base_is_over_target() -> None:
    report = analyse(["a", "b", "c"], 2)
    assert report.overTarget and not report.ok


def test_the_last_page_ending_on_a_heading_is_not_stranded_and_no_base_means_no_target() -> None:
    report = analyse(["Jane Doe\nSkills"], None)
    assert report.ok and report.targetPages is None


def test_contacts_survive_line_wraps_and_phone_formatting() -> None:
    pages = ["Jane Doe\n+91-9845012345 · jane@x.io\nlinkedin.com/in/\njane-doe", "Skills"]
    contacts = ["Jane Doe", "jane@x.io", "+91 98450 12345", "linkedin.com/in/jane-doe"]
    report = analyse(pages, None, contacts, [])
    assert report.ok and report.missingContacts == []


def test_a_contact_missing_from_the_text_is_reported() -> None:
    report = analyse(["Jane Doe\nSkills"], None, ["Jane Doe", "jane@x.io", "98450 12345"], [])
    assert report.missingContacts == ["jane@x.io", "98450 12345"] and not report.ok


def test_a_keyword_matches_whole_words_only() -> None:
    report = analyse(["Worked at Google on Kubernetes"], None, [], ["Go", "kubernetes"])
    assert report.missingKeywords == ["Go"] and not report.ok


def test_a_keyword_hyphenated_across_a_line_or_spread_over_two_is_found() -> None:
    pages = [
        "Ran Kuber-\nnetes and event-\ndriven systems on\nGoogle   Cloud, with \ufb01ne-tuning"
    ]
    keywords = ["Kubernetes", "event-driven", "Google Cloud", "fine-tuning"]
    assert analyse(pages, None, [], keywords).missingKeywords == []


PAGE = r"\documentclass{article}\begin{document}%s\end{document}"


@pytest.mark.skipif(not HAS_TEX, reason="pdflatex is not installed")
async def test_the_route_compiles_both_and_compares(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r1", "Engineer")
    owner = await user_id(signed_in)
    await BaseResume(
        userId=owner, templateId=PydanticObjectId(), templateName="Plain", tex=PAGE % "One page."
    ).insert()
    await TailoredResume(
        userId=owner,
        jobId=PydanticObjectId(job),
        matchId=PydanticObjectId(),
        filePath="out/r.tex",
        tex=PAGE % r"Intro.\par\section*{Education}\newpage IIT Bombay.",
    ).insert()

    report = (await signed_in.get(f"/resume/layout/{job}")).json()

    assert (report["pages"], report["targetPages"], report["overTarget"]) == (2, 1, True)
    assert report["strandedHeadings"] == ["Education (page 1)"]


@pytest.mark.skipif(not HAS_TEX, reason="pdflatex is not installed")
async def test_the_route_reports_a_lost_contact_and_a_lost_keyword(signed_in: AsyncClient) -> None:
    job = await add_job(signed_in, "r2", "Engineer")
    owner = await user_id(signed_in)
    match = await Match(
        userId=owner,
        jobId=PydanticObjectId(job),
        score=70,
        missing=[
            MissingKeyword(key="k8s", label="Kubernetes", evidence="k8s"),
            MissingKeyword(key="tf", label="Terraform", evidence="tf"),
        ],
        review=KeywordReview(state=ReviewState.SELECTED, selectedKeys=["k8s", "tf"]),
    ).insert()
    user = (await signed_in.get("/profile/getProfile")).json()
    await TailoredResume(
        userId=owner,
        jobId=PydanticObjectId(job),
        matchId=match.id,
        filePath="out/r.tex",
        tex=PAGE % (user["name"] + r"\par Ran Kubernetes."),
        selectedKeys=["k8s", "tf"],
    ).insert()

    report = (await signed_in.get(f"/resume/layout/{job}")).json()

    assert report["missingContacts"] == [user["email"]]
    assert report["missingKeywords"] == ["Terraform"] and not report["ok"]
