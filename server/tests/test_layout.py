"""The layout check: a tailored resume longer than its base, or a heading stranded at the
foot of a page, is reported rather than shipped."""

from __future__ import annotations

import shutil

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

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
