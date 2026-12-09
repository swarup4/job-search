"""P15-02 — stored answers suggested for questions the word match missed."""

from __future__ import annotations

import math
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from agents import answers
from agents.answers import Pick
from api import deps
from config.llm import GenerationError
from main import create_app
from mcp_servers.jobpilot_api.client import JobPilotApiError
from rag import ANSWER_MATCH_THRESHOLD

BANK = [
    {"key": "notice_period", "question": "What is your notice period?", "answer": "30 days"},
    {"key": "expected_ctc", "question": "Expected CTC (in LPA)", "answer": "45"},
    {"key": "current_ctc", "question": "Current CTC (in LPA)", "answer": "38"},
    {
        "key": "work_authorization",
        "question": "Are you authorized to work in India?",
        "answer": "Yes",
    },
    {"key": "empty", "question": "Anything else?", "answer": ""},
]

# Unit vectors on a circle: the angle decides the cosine, so each test can say how
# close two questions are.
ANGLES = {
    "What is your notice period?": 0,
    "How soon can you join?": 20,  # cos 20° = 0.94 to its match, cos 70° = 0.34 to CTC
    "Expected CTC (in LPA)": 90,
    "Current CTC (in LPA)": 95,
    "What salary do you expect?": 92,
    "What is your favourite colour?": 200,  # far from everything
    "Are you authorized to work in India?": 300,
}


class Embedder:
    calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        Embedder.calls.append(list(texts))
        vectors = []
        for text in texts:
            angle = math.radians(ANGLES[text])
            vectors.append([math.cos(angle), math.sin(angle)])
        return vectors


class Bank:
    def __init__(self, entries: list[dict[str, Any]]) -> None:
        self.entries = entries

    async def get_answer_bank(self) -> list[dict[str, Any]]:
        return self.entries


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """The model answers with whatever key `picks` holds for the question it is shown."""
    calls: list[dict[str, Any]] = []
    Embedder.calls = []
    monkeypatch.setattr(answers, "Embeddings", Embedder)
    monkeypatch.setattr(answers, "jobpilot_api", Bank(BANK))

    async def generate(shape: type, prompt: str, **kwargs: Any) -> Pick:
        calls.append({"prompt": prompt, **kwargs})
        for question, key in PICKS.items():
            if f'<document name="form_question">\n{question}\n' in prompt:
                return Pick(key=key)
        return Pick(key=None)

    monkeypatch.setattr(answers, "generate", generate)
    return calls


PICKS: dict[str, str | None] = {}


async def test_a_paraphrase_gets_the_stored_answer(model: list[dict[str, Any]]) -> None:
    PICKS.clear()
    PICKS["How soon can you join?"] = "notice_period"

    [suggestion] = await answers.suggest(["How soon can you join?"])

    assert (suggestion.key, suggestion.answer) == ("notice_period", "30 days")
    [call] = model
    assert call["system"] == answers.ANSWER_SYSTEM
    assert call["version"] == answers.ANSWER_VERSION
    # The model sees only the question and the close stored ones.
    assert "notice_period" in call["prompt"]
    assert "expected_ctc" not in call["prompt"]


async def test_the_model_chooses_between_close_neighbours(model: list[dict[str, Any]]) -> None:
    """Expected and current CTC sit side by side; similarity cannot tell them apart."""
    PICKS.clear()
    PICKS["What salary do you expect?"] = "expected_ctc"

    [suggestion] = await answers.suggest(["What salary do you expect?"])

    assert suggestion.key == "expected_ctc"
    prompt = model[0]["prompt"]
    assert "expected_ctc" in prompt and "current_ctc" in prompt


async def test_a_key_the_model_was_not_shown_is_refused(model: list[dict[str, Any]]) -> None:
    PICKS.clear()
    PICKS["How soon can you join?"] = "invented_key"

    [suggestion] = await answers.suggest(["How soon can you join?"])

    assert suggestion.key is None and suggestion.answer is None
    assert suggestion.reason == "no stored answer fits"


async def test_nothing_close_never_reaches_the_model(model: list[dict[str, Any]]) -> None:
    [suggestion] = await answers.suggest(["What is your favourite colour?"])

    assert suggestion.key is None
    assert suggestion.reason == "no stored answer is close"
    assert model == []


@pytest.mark.parametrize(
    "question",
    [
        "Are you legally authorized to work in this country?",
        "Will you now or in the future require visa sponsorship?",
        "Gender",
        "Please select your race / ethnicity",
        "Are you a protected veteran?",
        "Do you have a disability?",
        "What is your date of birth?",
        "Equal Employment Opportunity questions",
    ],
)
def test_legal_and_equal_opportunity_questions_are_sensitive(question: str) -> None:
    assert answers.sensitive(question)


@pytest.mark.parametrize(
    "question",
    [
        "What is your notice period?",
        "Average team size you managed",
        "Which page did you find us on?",
    ],
)
def test_ordinary_questions_are_not_sensitive(question: str) -> None:
    assert not answers.sensitive(question)


async def test_sensitive_questions_and_entries_never_reach_the_model(
    model: list[dict[str, Any]],
) -> None:
    PICKS.clear()
    PICKS["How soon can you join?"] = "notice_period"

    suggestions = await answers.suggest(
        ["Are you authorized to work in India?", "How soon can you join?"]
    )

    assert [(s.key, s.reason) for s in suggestions] == [
        (None, "yours to answer"),
        ("notice_period", "stored answer to the same question"),
    ]
    embedded = [text for call in Embedder.calls for text in call]
    assert "Are you authorized to work in India?" not in embedded
    assert all("work_authorization" not in call["prompt"] for call in model)
    # A stored answer with nothing in it is not a candidate either.
    assert "Anything else?" not in embedded


async def test_an_empty_bank_answers_without_any_model(
    model: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(answers, "jobpilot_api", Bank([]))

    [suggestion] = await answers.suggest(["How soon can you join?"])

    assert suggestion.reason == "the answer bank is empty"
    assert Embedder.calls == [] and model == []


async def test_answers_come_back_in_the_order_asked(model: list[dict[str, Any]]) -> None:
    PICKS.clear()
    PICKS["How soon can you join?"] = "notice_period"

    suggestions = await answers.suggest(
        ["What is your favourite colour?", "How soon can you join?", "How soon can you join?"]
    )

    assert [s.question for s in suggestions] == [
        "What is your favourite colour?",
        "How soon can you join?",
        "How soon can you join?",
    ]
    assert [s.key for s in suggestions] == [None, "notice_period", "notice_period"]
    # A repeated question is asked once.
    assert len(model) == 1


def test_the_threshold_is_a_recall_filter_below_every_related_score() -> None:
    assert ANSWER_MATCH_THRESHOLD <= 0.456


# --- the route ------------------------------------------------------------------------

AUTH = {"Authorization": "Bearer good"}


class FakeClient:
    def __init__(self) -> None:
        self.token: str | None = None

    def set_token(self, token: str) -> None:
        self.token = token

    async def get_account(self) -> dict[str, Any]:
        if self.token != "good":
            raise JobPilotApiError(401, "invalid token")
        return {"id": "u1"}


@pytest.fixture
async def api(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncClient]:
    monkeypatch.setattr(deps, "client", FakeClient())
    monkeypatch.setattr(deps, "_verified", {})
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test/api") as http:
        yield http


async def test_the_route_returns_suggestions(api: AsyncClient, model: list[dict[str, Any]]) -> None:
    PICKS.clear()
    PICKS["How soon can you join?"] = "notice_period"

    response = await api.post(
        "/answers/suggest", json={"questions": ["How soon can you join?"]}, headers=AUTH
    )

    assert response.status_code == 200, response.text
    assert response.json()["suggestions"] == [
        {
            "question": "How soon can you join?",
            "key": "notice_period",
            "answer": "30 days",
            "reason": "stored answer to the same question",
        }
    ]


async def test_the_route_needs_a_session(api: AsyncClient) -> None:
    response = await api.post("/answers/suggest", json={"questions": ["When can you join?"]})
    assert response.status_code == 401


async def test_the_route_refuses_an_empty_list(api: AsyncClient) -> None:
    response = await api.post("/answers/suggest", json={"questions": []}, headers=AUTH)
    assert response.status_code == 422


async def test_a_model_failure_is_a_502(api: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing(questions: list[str]) -> Any:
        raise GenerationError("the model returned no valid answer")

    monkeypatch.setattr(answers, "suggest", failing)

    response = await api.post(
        "/answers/suggest", json={"questions": ["When can you join?"]}, headers=AUTH
    )

    assert response.status_code == 502
