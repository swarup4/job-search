"""The interview prep pack keeps only stories that rest on the profile."""

from __future__ import annotations

from typing import Any

import pytest

from agents import interview
from agents.interview import (
    ROUND_TOPICS,
    TOPICS_PER_CALL,
    GapDraft,
    NotScored,
    PrepDraft,
    QuestionDraft,
    QuestionsDraft,
    Round,
    StoryDraft,
    TopicDraft,
    likely_questions,
    verified_pack,
)
from agents.inventory import Inventory, Skill
from agents.question_bank import Bank, Source, questions_in
from agents.research import Fact, Research
from config.llm import GenerationError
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


@pytest.fixture(autouse=True)
def bank(monkeypatch: pytest.MonkeyPatch) -> Bank:
    """No published questions unless a test adds some, and no download."""
    empty = Bank()

    async def load() -> Bank:
        return empty

    async def search(topic: str) -> list[dict[str, str]]:
        return []

    monkeypatch.setattr(interview, "load_bank", load)
    monkeypatch.setattr(interview, "search_web", search)
    monkeypatch.setattr(interview, "search_glassdoor", search)
    return empty


def story(requirement: str, bullet: str = "b1", result: str = "") -> StoryDraft:
    return StoryDraft(requirement=requirement, bullet=bullet, result=result)


def pack_of(*stories: StoryDraft, gaps: list[GapDraft] | None = None) -> dict[str, Any]:
    draft = PrepDraft(stories=list(stories), gaps=gaps or [])
    return verified_pack(
        draft, PROFILE, present=["RAG", "LangGraph", "Docker"], missing=["Kubernetes"]
    )


def test_a_story_is_the_users_own_bullet_under_a_stated_requirement() -> None:
    pack = pack_of(
        story("rag"),
        story("RAG", "b2"),
        story("LangGraph", "b9"),
        story("Rust", "b2"),
        story("Docker", "b1"),
    )

    # One per requirement, under the job's own label; an unknown or used bullet is dropped.
    assert pack["stories"] == [
        {
            "requirement": "RAG",
            "situation": "Lead Engineer at Acme",
            "action": "Built a RAG pipeline over 40k support articles",
            "result": "",
            "evidence": "Built a RAG pipeline over 40k support articles",
        }
    ]


def test_a_result_the_bullet_does_not_state_is_left_blank() -> None:
    """The real model wrote "reduced latency by 40%" for a bullet that said no such thing."""
    pack = pack_of(
        story("RAG", "b1", "Reduced latency by 40%"),
        story("Docker", "b2", "Ran Docker in production"),
    )
    # Nor is the whole bullet over again a result; a part of it that states one is.
    assert [s["result"] for s in pack["stories"]] == ["", ""]
    stated = pack_of(story("RAG", "b1", "over 40k support articles"))
    assert stated["stories"][0]["result"] == "over 40k support articles"


def test_a_gap_answer_with_an_invented_figure_is_dropped() -> None:
    def gap(requirement: str, answer: str) -> GapDraft:
        return GapDraft(requirement=requirement, answer=answer)

    assert pack_of(gaps=[gap("Kubernetes", "Ran 12 clusters.")])["gaps"] == []
    honest = [gap("RAG", "a present skill"), gap("Kubernetes", "Docker today; K8s next.")]
    assert [g["requirement"] for g in pack_of(gaps=honest)["gaps"]] == ["Kubernetes"]


def asks(topic: str, *questions: tuple[str, str, str]) -> TopicDraft:
    return TopicDraft(
        topic=topic,
        questions=[QuestionDraft(question=q, answer=a, bullet=b) for q, a, b in questions],
    )


def topics_in(prompt: str) -> list[str]:
    listed = prompt.split('<document name="topics">')[1].split("</document>")[0]
    return [line for line in listed.split("\n") if line.strip()]


async def questions_from(
    monkeypatch: pytest.MonkeyPatch, stage: Round, answer_topics: Any, prompts: list[str]
) -> dict[str, dict[str, Any]]:
    async def model(shape: type, prompt: str, **_: Any) -> QuestionsDraft:
        prompts.append(prompt)
        return QuestionsDraft(topics=answer_topics(topics_in(prompt), len(prompts)))

    monkeypatch.setattr(interview, "generate", model)
    groups = await likely_questions(
        stage, {"title": "E"}, "Run Docker.", [], PROFILE, ["Docker", "RAG"], ["Kubernetes"]
    )
    assert {group["round"] for group in groups} == {stage}
    return {group["topic"]: group for group in groups}


@pytest.mark.parametrize("stage", ROUND_TOPICS)
async def test_every_topic_of_a_round_is_asked_about(
    monkeypatch: pytest.MonkeyPatch, stage: Round
) -> None:
    skipped = "Docker" if stage == "technical" else ROUND_TOPICS[stage][0]

    def reply(topics: list[str], call: int) -> list[TopicDraft]:
        assert len(topics) <= TOPICS_PER_CALL
        # One topic is skipped the first time it is asked for.
        kept = [t for t in topics if not (t == skipped and call == 1)]
        return [asks(t.upper(), (f"What is {t}?", "x", ""), ("Why this?", "x", "")) for t in kept]

    prompts: list[str] = []
    found = await questions_from(monkeypatch, stage, reply, prompts)

    # The job's requirements belong to the technical round alone.
    stated = ["Docker", "RAG", "Kubernetes"] if stage == "technical" else []
    assert list(found) == [*stated, *ROUND_TOPICS[stage]]
    asked = [q["question"] for group in found.values() for q in group["questions"]]
    assert asked.count("Why this?") == 1
    assert all("Run Docker." in prompt for prompt in prompts)
    # The resume goes only to the questions about the candidate.
    personal = stage in ("screening", "behavioural")
    assert all(("40k support" in prompt) == personal for prompt in prompts)


async def test_published_questions_are_kept_and_the_model_writes_only_the_rest(
    monkeypatch: pytest.MonkeyPatch, bank: Bank
) -> None:
    listed = Source("acme/list", "README.md", "MIT", "docker")
    text = "\n".join(f"{n}. ### Point {n}?\n   {'An answer. ' * 6}" for n in range(1, 9))
    bank.topics = [(listed, questions_in(text, listed))]

    def reply(topics: list[str], call: int) -> list[TopicDraft]:
        assert "Docker" not in topics
        return [asks(t, (f"What is {t}?", "x", "")) for t in topics]

    found = await questions_from(monkeypatch, "technical", reply, [])
    assert {q["source"] for q in found["Docker"]["questions"]} == {"acme/list, MIT"}
    assert "source" not in found["RAG"]["questions"][0]

    # Questions about the candidate never come from a list.
    personal = await questions_from(monkeypatch, "behavioural", reply, [])
    assert not any("source" in q for group in personal.values() for q in group["questions"])


async def test_glassdoor_questions_join_the_technical_round_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = [{"question": "Describe OSPF areas", "answer": "a", "source": "Glassdoor", "url": "u"}]

    async def search(company: str) -> list[dict[str, str]]:
        return asked

    def reply(topics: list[str], call: int) -> list[TopicDraft]:
        return [asks(t, (f"What is {t}?", "x", "")) for t in topics]

    monkeypatch.setattr(interview, "search_glassdoor", search)
    technical = await questions_from(monkeypatch, "technical", reply, [])
    assert [g["questions"] for t, g in technical.items() if "Glassdoor" in t] == [asked]
    for stage in ("design", "behavioural"):
        assert not any(
            "Glassdoor" in t for t in await questions_from(monkeypatch, stage, reply, [])
        )


async def test_the_web_is_searched_only_for_skills_no_list_covers(
    monkeypatch: pytest.MonkeyPatch, bank: Bank
) -> None:
    listed = Source("acme/list", "README.md", "MIT", "docker")
    text = "\n".join(f"{n}. ### Point {n}?\n   {'An answer. ' * 6}" for n in range(1, 9))
    bank.topics = [(listed, questions_in(text, listed))]
    searched: list[str] = []

    async def search(topic: str) -> list[dict[str, str]]:
        searched.append(topic)
        page = {"question": "Why pods?", "answer": "Because.", "source": "x.test", "url": "u"}
        return [page] if topic == "Kubernetes" else []

    def reply(topics: list[str], call: int) -> list[TopicDraft]:
        assert "Kubernetes" not in topics
        return [asks(t, (f"What is {t}?", "x", "")) for t in topics]

    monkeypatch.setattr(interview, "search_web", search)
    found = await questions_from(monkeypatch, "technical", reply, [])
    assert found["Kubernetes"]["questions"][0]["question"] == "Why pods?"
    assert searched == ["RAG", "Kubernetes"]

    await questions_from(monkeypatch, "design", reply, [])
    await questions_from(monkeypatch, "behavioural", reply, [])
    assert searched == ["RAG", "Kubernetes"]


async def test_a_topic_answered_as_the_candidate_is_asked_for_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reply(topics: list[str], call: int) -> list[TopicDraft]:
        answer = "I use layers." if call == 1 else "Layers are cached."
        return [asks(t, (f"What is {t}?", answer, "")) for t in topics]

    found = await questions_from(monkeypatch, "technical", reply, [])
    assert found["Docker"]["questions"][0]["answer"] == "Layers are cached."


async def test_an_answer_never_claims_something_for_the_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reply(topics: list[str], call: int) -> list[TopicDraft]:
        return [
            asks(
                t,
                (f"{t} 1", "I cut latency.", "b1"),
                (f"{t} 2", "Mention the 40% gain.", "b9"),
                (f"{t} 3", "Describe running Kubernetes.", ""),
                (f"{t} 4", "Explain how I/O waits show up.", "b1"),
            )
            for t in topics
        ]

    found = await questions_from(monkeypatch, "behavioural", reply, [])
    about_them = found["Teamwork and leadership"]["questions"]
    assert [bool(q["answer"]) for q in about_them] == [False, False, False, True]
    bullet = "Lead Engineer at Acme: Built a RAG pipeline over 40k support articles"
    assert [q["example"] for q in about_them] == [bullet, "", "", bullet]

    # A knowledge answer may carry figures and any technology, but no borrowed experience.
    knowledge = (await questions_from(monkeypatch, "technical", reply, []))["Docker"]["questions"]
    assert [bool(q["answer"]) for q in knowledge] == [False, True, True, True]
    assert not any(q["example"] for q in knowledge)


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

    async def get_description_for_job(self, job_id: str) -> dict[str, Any]:
        return {"url": "u", "jdText": "Build retrieval for anvils."}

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
        await interview.build_prep("j1", "technical")


@pytest.mark.parametrize(
    ("stage", "builds"),
    [
        ("screening", {"research", "researchNote"}),
        ("technical", {"gaps"}),
        ("design", set()),
        ("behavioural", {"stories"}),
    ],
)
async def test_a_round_builds_and_stores_only_its_own_part(
    monkeypatch: pytest.MonkeyPatch, stage: Round, builds: set[str]
) -> None:
    api = Api({"present": [{"label": "RAG"}], "missing": [{"label": "Kubernetes", "key": "k"}]})
    ran: list[str] = []

    async def model(shape: type, prompt: str, **_: Any) -> PrepDraft | QuestionsDraft:
        if shape is QuestionsDraft:
            assert "Build retrieval for anvils." in prompt
            assert ("Acme makes anvils." in prompt) == (stage == "screening")
            return QuestionsDraft(topics=[asks(ROUND_TOPICS[stage][0], ("Why?", "Say why.", ""))])
        ran.append("evidence")
        assert "b2 [Lead Engineer at Acme] Ran Docker in production" in prompt
        return PrepDraft(
            stories=[story("RAG")],
            gaps=[GapDraft(requirement="Kubernetes", answer="Docker today; K8s next.")],
        )

    async def inventory(profile: dict[str, Any]) -> Inventory:
        ran.append("inventory")
        return Inventory(
            profileHash="h",
            modelName="m",
            skills=[Skill(id="s1", label="RAG", kind="practice", evidence="Built a RAG pipeline")],
        )

    async def researched(job: dict[str, Any]) -> Research:
        ran.append("research")
        return Research(facts=[Fact(fact="Acme makes anvils.", source="Wikipedia: Acme", url="u")])

    monkeypatch.setattr(interview, "jobpilot_api", api)
    monkeypatch.setattr(interview, "generate", model)
    monkeypatch.setattr(interview, "ensure_inventory", inventory)
    monkeypatch.setattr(interview, "research_company", researched)

    pack = await interview.build_prep("j1", stage)

    assert api.stored is pack and pack["promptVersion"] == interview.PREP_VERSION
    assert set(pack) == {"questionGroups", "modelName", "promptVersion", *builds}
    assert [group["round"] for group in pack["questionGroups"]] == [stage]
    # Slow steps another round needs are not run for this one.
    assert (
        ran
        == {
            "screening": ["research"],
            "technical": ["inventory", "evidence"],
            "design": [],
            "behavioural": ["evidence"],
        }[stage]
    )
    assert [s["requirement"] for s in pack.get("stories", [])] == ["RAG"] * ("stories" in builds)
    assert [g["requirement"] for g in pack.get("gaps", [])] == ["Kubernetes"] * ("gaps" in builds)


async def test_a_round_with_no_usable_question_is_an_error_not_an_empty_tab(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = Api({"present": [], "missing": []})

    async def model(shape: type, prompt: str, **_: Any) -> QuestionsDraft:
        return QuestionsDraft(topics=[])

    monkeypatch.setattr(interview, "jobpilot_api", api)
    monkeypatch.setattr(interview, "generate", model)
    with pytest.raises(GenerationError):
        await interview.build_prep("j1", "design")
    assert api.stored is None
