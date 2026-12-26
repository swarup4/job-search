"""The default resume and the two PDF downloads.

The PDFs compile the stored .tex with pdflatex — a reversal of FR-4.4 for the
download button only. pdflatex is external, so the compiling tests skip without it;
its absence itself is tested by hiding it.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

import import_templates
from modules.resume import TailoredResume
from modules.resume import compile as resume_compile
from modules.resume.compile import TEXBIN
from tests.test_board import user_id
from tests.test_multi_account import sign_up
from tests.test_search import add_job
from tests.test_template import upload

HAS_TEX = bool(shutil.which("pdflatex") or shutil.which("pdflatex", path=TEXBIN))
needs_tex = pytest.mark.skipif(not HAS_TEX, reason="pdflatex is not installed")

DOCUMENT = "\\documentclass{article}\n\\begin{document}\nJane Doe\n\\end{document}\n"
BROKEN = "\\documentclass{article}\n\\begin{document}\n\\undefinedcommand\n\\end{document}\n"


@pytest.fixture
def no_pdflatex(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A machine without TeX: nothing on PATH, the BasicTeX folder empty, no override."""
    monkeypatch.delenv("PDFLATEX_BIN", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(resume_compile, "TEXBIN", str(tmp_path))


async def save_base(client: AsyncClient, tex: str = DOCUMENT, name: str = "Classic") -> dict:
    template = await upload(client, name=name)
    response = await client.put("/resume/base", json={"templateId": template["id"], "tex": tex})
    assert response.status_code == 200, response.text
    return response.json()


async def tailored(client: AsyncClient, tex: str = DOCUMENT) -> str:
    job = await add_job(client, "pdf-1", "Engineer")
    await TailoredResume(
        userId=await user_id(client),
        jobId=PydanticObjectId(job),
        matchId=PydanticObjectId(),
        filePath="output/tailored/Acme Engineer.tex",
        tex=tex,
    ).insert()
    return job


# --- GET / PUT base ----------------------------------------------------------


async def test_no_base_resume_is_a_404(signed_in: AsyncClient) -> None:
    assert (await signed_in.get("/resume/base")).status_code == 404


async def test_the_base_resume_is_stored_verbatim(signed_in: AsyncClient) -> None:
    saved = await save_base(signed_in)
    assert saved["templateName"] == "Classic"
    assert saved["tex"] == DOCUMENT

    read = (await signed_in.get("/resume/base")).json()
    assert (read["id"], read["tex"], read["templateId"]) == (
        saved["id"],
        DOCUMENT,
        saved["templateId"],
    )


async def test_saving_again_replaces_the_one_base_resume(signed_in: AsyncClient) -> None:
    first = await save_base(signed_in)
    second = await save_base(signed_in, tex="% v2\n" + DOCUMENT, name="Modern")

    assert second["id"] == first["id"]
    assert second["templateName"] == "Modern"
    assert second["templateId"] != first["templateId"]

    read = (await signed_in.get("/resume/base")).json()
    assert read["tex"].startswith("% v2")


async def test_an_unknown_template_is_refused(signed_in: AsyncClient) -> None:
    response = await signed_in.put(
        "/resume/base", json={"templateId": str(PydanticObjectId()), "tex": DOCUMENT}
    )
    assert response.status_code == 404
    assert (await signed_in.get("/resume/base")).status_code == 404


async def test_put_base_rejects_a_bad_body(signed_in: AsyncClient) -> None:
    template = await upload(signed_in)

    for body in (
        {"templateId": template["id"], "tex": ""},
        {"templateId": template["id"]},
        {"templateId": "not-an-id", "tex": DOCUMENT},
        {"tex": DOCUMENT},
    ):
        assert (await signed_in.put("/resume/base", json=body)).status_code == 422, body


async def test_base_resume_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/resume/base")).status_code == 401
    body = {"templateId": str(PydanticObjectId()), "tex": DOCUMENT}
    assert (await client.put("/resume/base", json=body)).status_code == 401


async def test_one_accounts_base_resume_is_not_anothers(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    client.headers.update(one)
    await save_base(client)
    del client.headers["Authorization"]

    assert (await client.get("/resume/base", headers=two)).status_code == 404
    assert (await client.get("/resume/base/pdf", headers=two)).status_code == 404


# --- GET base/pdf ------------------------------------------------------------


async def test_base_pdf_without_a_base_resume_is_a_404(signed_in: AsyncClient) -> None:
    assert (await signed_in.get("/resume/base/pdf")).status_code == 404


async def test_base_pdf_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/resume/base/pdf")).status_code == 401


@pytest.mark.usefixtures("no_pdflatex")
async def test_base_pdf_without_pdflatex_is_a_503(signed_in: AsyncClient) -> None:
    await save_base(signed_in)
    response = await signed_in.get("/resume/base/pdf")
    assert response.status_code == 503
    assert "pdflatex" in response.json()["detail"]


@needs_tex
async def test_base_pdf_compiles_the_stored_tex(signed_in: AsyncClient) -> None:
    await save_base(signed_in, name="Ocean Blue")

    response = await signed_in.get("/resume/base/pdf")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert 'filename="Ocean_Blue.pdf"' in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")


@needs_tex
async def test_the_shipped_template_compiles(signed_in: AsyncClient) -> None:
    profile = {"headline": "R&D Lead", "summary": "Builds agents."}
    await signed_in.post("/profile/createProfile", json=profile)
    await signed_in.post("/profile/addSkill", json={"name": "R&D", "items": ["C#", "Go"]})
    await import_templates.store()
    [live] = (await signed_in.get("/template", params={"status": "true"})).json()
    rendered = (await signed_in.get(f"/template/render/{live['id']}")).json()["tex"]
    payload = {"templateId": live["id"], "tex": rendered}
    assert (await signed_in.put("/resume/base", json=payload)).status_code == 200

    response = await signed_in.get("/resume/base/pdf")
    assert response.status_code == 200, response.text


@needs_tex
async def test_base_pdf_that_will_not_compile_is_a_422(signed_in: AsyncClient) -> None:
    await save_base(signed_in, tex=BROKEN)
    response = await signed_in.get("/resume/base/pdf")
    assert response.status_code == 422
    assert "Undefined control sequence" in response.json()["detail"]


@needs_tex
async def test_base_pdf_cannot_read_files_outside_its_folder(
    signed_in: AsyncClient, tmp_path: Path
) -> None:
    secret = tmp_path / "secret.tex"
    secret.write_text("SECRETMARKER\n", encoding="utf-8")
    await save_base(signed_in, tex=DOCUMENT.replace("Jane Doe", f"\\input{{{secret}}}"))

    response = await signed_in.get("/resume/base/pdf")
    assert response.status_code == 422, "pdflatex read an absolute path"
    assert "SECRETMARKER" not in response.text


# --- GET pdf/{job_id} --------------------------------------------------------


async def test_tailored_pdf_without_a_tailored_resume_is_a_404(signed_in: AsyncClient) -> None:
    assert (await signed_in.get(f"/resume/pdf/{PydanticObjectId()}")).status_code == 404


async def test_tailored_pdf_rejects_a_bad_id(signed_in: AsyncClient) -> None:
    assert (await signed_in.get("/resume/pdf/not-an-id")).status_code == 422


async def test_tailored_pdf_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get(f"/resume/pdf/{PydanticObjectId()}")).status_code == 401


async def test_another_accounts_tailored_pdf_is_a_404(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    client.headers.update(one)
    job = await tailored(client)
    del client.headers["Authorization"]

    assert (await client.get(f"/resume/pdf/{job}", headers=two)).status_code == 404


@pytest.mark.usefixtures("no_pdflatex")
async def test_tailored_pdf_without_pdflatex_is_a_503(signed_in: AsyncClient) -> None:
    job = await tailored(signed_in)
    assert (await signed_in.get(f"/resume/pdf/{job}")).status_code == 503


@needs_tex
async def test_tailored_pdf_compiles_the_latest_version(signed_in: AsyncClient) -> None:
    job = await tailored(signed_in)

    response = await signed_in.get(f"/resume/pdf/{job}")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    assert 'filename="Acme_Engineer.pdf"' in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")
