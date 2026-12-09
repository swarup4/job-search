"""P10-02 — starting a labelled set, with the server faked."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from eval import export
from eval.dataset import load

PROFILE: dict[str, Any] = {
    "id": "u1",
    "name": "Real Name",
    "email": "real@example.com",
    "role": "Backend Engineer",
    "profilePicture": "data:image/png;base64,AAAA",
    "profile": {
        "id": "p1",
        "userId": "u1",
        "headline": "Backend engineer",
        "phone": "+91 99999 99999",
        "location": "Pune",
        "summary": "Python services.",
        "links": [{"label": "GitHub", "value": "https://github.com/real"}],
        "languages": [{"name": "English", "level": "fluent"}],
        "createdAt": "2026-01-01T00:00:00Z",
    },
    "work": [
        {
            "id": "w1",
            "userId": "u1",
            "title": "Engineer",
            "company": "Acme",
            "start": "2020",
            "bullets": ["Built Python services"],
            "projects": [],
        }
    ],
    "skill": [{"id": "s1", "name": "Languages", "items": ["Python"]}],
    "education": [],
    "certification": [],
}

JOBS = {
    "j1": {"id": "j1", "title": "Platform Engineer", "company": "Example", "location": "Pune"},
    "j2": {"id": "j2", "title": "SRE", "company": "Other", "location": "Remote"},
}
TEXTS = {"j1": "# Platform Engineer\n\nKubernetes and Terraform.", "j2": "  SRE with Go.  "}


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    async def get_job(job_id: str) -> dict[str, Any]:
        return JOBS[job_id]

    async def get_description_for_job(job_id: str) -> dict[str, Any] | None:
        return {"jdText": TEXTS[job_id]} if job_id in TEXTS else None

    async def get_profile() -> dict[str, Any]:
        return PROFILE

    monkeypatch.setattr(export.client, "set_token", lambda token: seen.update(token=token))
    monkeypatch.setattr(export.client, "get_job", get_job)
    monkeypatch.setattr(export.client, "get_description_for_job", get_description_for_job)
    monkeypatch.setattr(export.client, "get_profile", get_profile)
    monkeypatch.setenv("JOBPILOT_PAT", "jp_pat_abc")
    return seen


def test_the_profile_loses_its_personal_details() -> None:
    kept = export.anonymise(PROFILE, "Candidate")

    assert kept["name"] == "Candidate"
    flat = json.dumps(kept)
    for detail in ("Real Name", "real@example.com", "99999", "github.com/real", "base64", "u1"):
        assert detail not in flat
    assert kept["profile"]["summary"] == "Python services."
    assert kept["profile"]["languages"] == [{"name": "English", "level": "fluent"}]
    assert kept["work"][0] == {
        "title": "Engineer",
        "company": "Acme",
        "start": "2020",
        "bullets": ["Built Python services"],
        "projects": [],
    }


def test_main_writes_a_set_with_every_label_empty(server: dict[str, Any], tmp_path: Path) -> None:
    out = tmp_path / "data" / "set.json"

    assert export.main(["--jobs", "j1, j2,j1", "--out", str(out)]) == 0

    assert server["token"] == "jp_pat_abc"
    labelled = load(out)
    assert [posting.id for posting in labelled.postings] == ["j1", "j2"]
    first = labelled.postings[0]
    assert (first.title, first.company, first.location) == ("Platform Engineer", "Example", "Pune")
    assert first.jdText == TEXTS["j1"]
    assert labelled.postings[1].jdText == "SRE with Go."
    assert first.requirements == []
    assert first.details.model_dump() == dict.fromkeys(first.details.model_dump())
    assert first.verdicts["me"].model_dump() == {"present": [], "missing": [], "nearMisses": []}
    assert [profile.id for profile in labelled.profiles] == ["me"]
    assert labelled.profiles[0].profile["name"] == "Candidate"


def test_a_job_with_no_text_stops_the_export(server: dict[str, Any], tmp_path: Path) -> None:
    JOBS["j3"] = {"id": "j3", "title": "T", "company": "C", "location": "L"}
    out = tmp_path / "set.json"
    try:
        with pytest.raises(SystemExit, match="no job description is stored for: j3"):
            export.main(["--jobs", "j1,j3", "--out", str(out)])
    finally:
        del JOBS["j3"]
    assert not out.exists()


def test_an_existing_file_is_never_overwritten(server: dict[str, Any], tmp_path: Path) -> None:
    out = tmp_path / "set.json"
    out.write_text("labels", encoding="utf-8")

    with pytest.raises(SystemExit, match="may hold labels"):
        export.main(["--jobs", "j1", "--out", str(out)])
    assert out.read_text(encoding="utf-8") == "labels"


def test_a_session_token_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JOBPILOT_PAT", "eyJhbGciOi")

    with pytest.raises(SystemExit, match="personal access token"):
        export.main(["--jobs", "j1", "--out", str(tmp_path / "set.json")])
