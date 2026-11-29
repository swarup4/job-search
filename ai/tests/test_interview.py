"""The interview prep pack keeps only stories that rest on the profile."""

from __future__ import annotations

from typing import Any

import pytest

from agents import interview
from agents.interview import GapDraft, NotScored, PrepDraft, StoryDraft, verified_pack
from agents.inventory import Inventory, Skill
from mcp_servers.jobpilot_api.client import JobPilotApiError

PROFILE = {
    "name": "A",
    "work": [
        {
            "title": "Lead Engineer",
            "company": "Acme",
            "bullets": [
                "Built a RAG pipeline over 40k support articles",
                "Ran Docker in production",
            ],
        }
    ],
    "skill": [{"name": "GenAI", "items": ["RAG", "LangGraph"]}],
    "education": [],
    "certification": [],
}


def story(requirement: str, evidence: str) -> StoryDraft:
    return StoryDraft(
        requirement=requirement, situation="s", action="a", result="r", evidence=evidence
    )


def test_a_story_must_quote_the_profile_and_name_a_stated_requirement() -> None:
    draft = PrepDraft(
        questions=["Tell us about RAG.", "  "],
        stories=[
            story("rag", "Built a RAG pipeline over 40k support articles"),
            story("RAG", "Built a RAG pipeline over 40k support articles"),
            story("LangGraph", "Shipped LangGraph agents to 2 million users"),
            story("Rust", "Built a RAG pipeline over 40k support articles"),
        ],
        gaps=[
            GapDraft(requirement="Kubernetes", answer="Docker in production; K8s next."),
            GapDraft(requirement="RAG", answer="claims a present skill as a gap"),
        ],
    )

    pack = verified_pack(draft, PROFILE, present=["RAG", "LangGraph"], missing=["Kubernetes"])

    # One story per requirement, under the job's own label; an invented line is dropped.
    assert [s["requirement"] for s in pack["stories"]] == ["RAG"]
    assert [g["requirement"] for g in pack["gaps"]] == ["Kubernetes"]
    assert pack["questions"] == ["Tell us about RAG."]


class Api:
    def __init__(self, match: dict[str, Any] | Exception) -> None:
        self.match = match
        self.stored: dict[str, Any] | None = None

    async def get_job(self, job_id: str) -> dict[str, Any]:
        return {"id": job_id, "title": "GenAI Engineer", "company": "Acme"}

    async def get_match(self, job_id: str) -> dict[str, Any]:
        if isinstance(self.match, Exception):
            raise self.match
        return self.match

    async def get_profile(self) -> dict[str, Any]:
        return PROFILE

    async def store_prep(self, job_id: str, pack: dict[str, Any]) -> dict[str, Any]:
        self.stored = pack
        return pack


async def refuse(*args: Any, **kwargs: Any) -> None:
    raise AssertionError("the model was called")


@pytest.mark.parametrize(
    "match",
    [JobPilotApiError(404, "no match"), {"gate": "gate-location", "present": [], "missing": []}],
)
async def test_no_pack_without_a_scored_match(
    monkeypatch: pytest.MonkeyPatch, match: dict[str, Any] | Exception
) -> None:
    monkeypatch.setattr(interview, "jobpilot_api", Api(match))
    monkeypatch.setattr(interview, "generate", refuse)

    with pytest.raises(NotScored):
        await interview.build_prep("j1")


async def test_a_pack_is_built_checked_and_stored(monkeypatch: pytest.MonkeyPatch) -> None:
    api = Api({"present": [{"label": "RAG"}], "missing": [{"label": "Kubernetes", "key": "k"}]})
    prompts: list[str] = []

    async def model(shape: type, prompt: str, **_: Any) -> PrepDraft:
        prompts.append(prompt)
        return PrepDraft(
            questions=["How did you evaluate retrieval?"],
            stories=[story("RAG", "Built a RAG pipeline over 40k support articles")],
            gaps=[GapDraft(requirement="Kubernetes", answer="Docker today; K8s next.")],
        )

    async def inventory(profile: dict[str, Any]) -> Inventory:
        return Inventory(
            profileHash="h",
            modelName="m",
            skills=[Skill(id="s1", label="RAG", kind="practice", evidence="Built a RAG pipeline")],
        )

    monkeypatch.setattr(interview, "jobpilot_api", api)
    monkeypatch.setattr(interview, "generate", model)
    monkeypatch.setattr(interview, "ensure_inventory", inventory)

    pack = await interview.build_prep("j1")

    assert pack["stories"][0]["requirement"] == "RAG"
    assert pack["promptVersion"] == interview.PREP_VERSION and api.stored is pack
    assert '<document name="present">' in prompts[0] and "Kubernetes" in prompts[0]
