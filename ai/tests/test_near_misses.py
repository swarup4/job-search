"""EV-07 — the near-miss measurement, with the embedding model faked."""

from __future__ import annotations

import pytest

from eval import near_misses
from eval.dataset import LabelledPosting, LabelledProfile, LabelledSet, LabelledVerdicts
from eval.metrics import threshold_sweep
from rag.embeddings import Vector

PROFILE = {
    "name": "A Candidate",
    "role": "Backend Engineer",
    "profile": {
        "headline": "Backend engineer",
        "summary": "",
        "languages": [{"name": "English", "level": "fluent"}],
    },
    "work": [
        {
            "title": "Backend Engineer",
            "company": "Acme",
            "bullets": ["Shipped a   GitHub Actions pipeline", "ok"],
            "projects": [{"name": "Search", "bullets": ["Built a RAG service"]}],
        }
    ],
    "skill": [{"name": "Cloud", "items": ["AWS", "Go"]}],
    "certification": [{"name": "CKA", "issuer": "CNCF"}],
    "education": [{"degree": "BTech", "institution": "NIT"}],
}

# A label leans toward the chunk it is near; every other chunk sits on an axis of its own.
AXES = {
    "Shipped a GitHub Actions pipeline": [1.0, 0.0, 0.0, 0.0],
    "Built a RAG service": [0.0, 1.0, 0.0, 0.0],
    "CI/CD": [0.8, 0.0, 0.6, 0.0],
    "retrieval-augmented generation": [0.0, 0.7, 0.7, 0.0],
    "COBOL": [0.0, 0.5, 0.866, 0.0],
}


class FakeEmbeddings:
    model = "fake-embed"

    async def embed(self, texts: list[str]) -> list[Vector]:
        return [AXES.get(text, [0.0, 0.0, 0.0, 1.0]) for text in texts]


def labelled(near: list[str], missing: list[str]) -> LabelledSet:
    return LabelledSet(
        postings=[
            LabelledPosting(
                id="p1",
                jdText="x",
                requirements=missing,
                verdicts={"c1": LabelledVerdicts(missing=missing, nearMisses=near)},
            )
        ],
        profiles=[LabelledProfile(id="c1", profile=PROFILE)],
    )


def test_the_chunks_are_the_ones_the_server_stores() -> None:
    assert near_misses.profile_chunks(PROFILE) == [
        "Backend engineer",
        "English (fluent)",
        "Backend Engineer at Acme",
        "Shipped a GitHub Actions pipeline",
        "Built a RAG service",
        "AWS",
        "CKA — CNCF",
        "BTech, NIT",
    ]


def test_a_near_miss_must_be_labelled_missing() -> None:
    with pytest.raises(ValueError, match="CI/CD"):
        LabelledVerdicts(missing=["Go"], nearMisses=["CI/CD"])


def test_a_threshold_counts_right_and_wrong_hints() -> None:
    rows = threshold_sweep([0.6, 0.7], [0.5, 0.65], [0.55, 0.66])

    assert rows[0] == {
        "threshold": 0.55,
        "flaggedRelated": 2,
        "flaggedUnrelated": 1,
        "recall": 1.0,
        "precision": pytest.approx(0.6667, abs=1e-4),
    }
    assert rows[1]["flaggedRelated"] == 1 and rows[1]["flaggedUnrelated"] == 0


async def test_separated_groups_give_a_clean_threshold() -> None:
    report = await near_misses.measure(
        labelled(["CI/CD", "retrieval-augmented generation"],
                 ["CI/CD", "retrieval-augmented generation", "COBOL"]),
        FakeEmbeddings(),  # type: ignore[arg-type]
    )  # fmt: skip

    by_label = {row["label"]: row for row in report["scores"]}
    assert by_label["CI/CD"]["nearest"] == "Shipped a GitHub Actions pipeline"
    assert by_label["CI/CD"]["score"] == pytest.approx(0.8)
    assert by_label["COBOL"]["related"] is False
    assert report["separated"] is True
    clean = report["lowestCleanThreshold"]
    assert clean is not None and clean["flaggedUnrelated"] == 0 and clean["recall"] == 1.0


async def test_overlapping_groups_are_reported_as_such() -> None:
    report = await near_misses.measure(
        labelled(["retrieval-augmented generation"], ["retrieval-augmented generation", "CI/CD"]),
        FakeEmbeddings(),  # type: ignore[arg-type]
    )

    assert report["separated"] is False
    assert report["lowestCleanThreshold"] is None
    assert "overlap" in near_misses.render(report)
