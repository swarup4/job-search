"""The near-miss arithmetic, and the embedding call it rests on. (OS-02)"""

from __future__ import annotations

from typing import Any

import pytest
import voyageai.error

from rag import embeddings
from rag.embeddings import EmbeddingError, Embeddings, cosine, nearest


def test_identical_directions_score_one() -> None:
    assert cosine([1.0, 0.0], [2.0, 0.0]) == 1.0


def test_orthogonal_directions_score_zero() -> None:
    assert cosine([1.0, 0.0], [0.0, 1.0]) == 0.0


def test_a_zero_vector_scores_zero_rather_than_dividing_by_it() -> None:
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_nearest_picks_the_closest_candidate() -> None:
    index, score = nearest([1.0, 0.0], [[0.0, 1.0], [0.9, 0.1], [0.5, 0.5]])
    assert index == 1
    assert score > 0.9


def test_nearest_on_nothing_is_not_a_match() -> None:
    assert nearest([1.0, 0.0], []) == (-1, 0.0)


# --- the call itself, against a stubbed Voyage client --------------------------


class FakeVoyage:
    """Stands in for `voyageai.AsyncClient`, answering from a queue and recording
    every call and how the client was built."""

    def __init__(self) -> None:
        self.built: list[dict[str, Any]] = []
        self.calls: list[dict[str, Any]] = []
        self.replies: list[Any] = []

    def reply(self, *vectors: list[float]) -> None:
        self.replies.append(type("Reply", (), {"embeddings": list(vectors)})())

    def client(self, **kwargs: Any) -> FakeVoyage:
        self.built.append(kwargs)
        return self

    async def embed(self, texts: list[str], **kwargs: Any) -> Any:
        self.calls.append({"texts": texts, **kwargs})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def voyage(monkeypatch: pytest.MonkeyPatch) -> FakeVoyage:
    fake = FakeVoyage()
    monkeypatch.setattr(embeddings.voyageai, "AsyncClient", fake.client)
    return fake


def model(**overrides: Any) -> Embeddings:
    return Embeddings(**{"dimensions": 2, **overrides})


async def test_texts_go_up_in_one_call_to_the_configured_model(voyage: FakeVoyage) -> None:
    voyage.reply([1.0, 0.0], [0.0, 1.0])

    vectors = await model(model="voyage-4-lite").embed(["a", "b"])

    assert vectors == [[1.0, 0.0], [0.0, 1.0]]
    assert voyage.calls == [{"texts": ["a", "b"], "model": "voyage-4-lite", "output_dimension": 2}]


async def test_the_key_and_tries_reach_the_client(voyage: FakeVoyage) -> None:
    """The SDK's `max_retries` counts every try, the first included."""
    model(api_key="pa-test", attempts=3, timeout=30)

    assert voyage.built == [{"api_key": "pa-test", "max_retries": 3, "timeout": 30}]


async def test_no_texts_asks_nothing(voyage: FakeVoyage) -> None:
    assert await model().embed([]) == []
    assert voyage.calls == []


async def test_a_model_of_another_size_is_refused(voyage: FakeVoyage) -> None:
    """Vectors of the wrong length would be stored and then silently left out of every
    search. Refusing them here names the cause."""
    voyage.reply([1.0, 0.0, 0.0])

    with pytest.raises(EmbeddingError, match="3-dimension"):
        await model(dimensions=2).embed(["a"])


async def test_fewer_vectors_than_texts_is_refused(voyage: FakeVoyage) -> None:
    voyage.reply([1.0, 0.0])

    with pytest.raises(EmbeddingError, match="1 vectors for 2 texts"):
        await model().embed(["a", "b"])


async def test_a_voyage_failure_ends_in_an_error_naming_the_model(voyage: FakeVoyage) -> None:
    """Callers catch EmbeddingError, not the SDK's own errors."""
    voyage.replies.append(voyageai.error.RateLimitError("slow down"))

    with pytest.raises(EmbeddingError, match="voyage-4-lite.*RateLimitError"):
        await model(model="voyage-4-lite").embed(["a"])
