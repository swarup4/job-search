"""Embeddings for the near-miss check — Voyage's hosted API, through its SDK.

The one place in this repo where text leaves the machine (invariant 3): profile chunks,
requirement labels, screening questions and resume bullets are sent to Voyage to be
embedded. Generation stays local. No other file imports `voyageai`.

Every text is embedded the same way (no `input_type`): a requirement label and a
profile span go up through one call, with no query or document side to get wrong.
"""

from __future__ import annotations

import asyncio
import math
import os
from collections.abc import Sequence

import voyageai
import voyageai.error

import config  # noqa: F401 — imported for its .env load

VOYAGE_API_KEY = os.environ.get("VOYAGE_API_KEY", "")
# Shown on the Settings screen: where the embedded text goes.
EMBED_HOST = "api.voyageai.com"
EMBED_MODEL = os.environ.get("VOYAGE_EMBED_MODEL", "voyage-4-lite")
# Asked for on every call and checked on every reply. Vectors of another size would be
# stored and then silently left out of every search.
EMBED_DIMS = int(os.environ.get("VOYAGE_EMBED_DIMS", "1024"))
EMBED_TIMEOUT = float(os.environ.get("EMBED_TIMEOUT", "120"))
# Total tries, the first included. The SDK retries only rate limits, a busy service and
# timeouts; a refused request is not tried again.
EMBED_ATTEMPTS = int(os.environ.get("EMBED_ATTEMPTS", "3"))

# The cosine at or above which a profile span is offered as a near miss for a Missing
# requirement. It belongs to one embedding model: a cosine from one model says nothing
# about the scale of another.
#
# PROVISIONAL. Read on 2026-12-12 with `python -m rag.embeddings` on `voyage-4-lite`:
# the 8 related labels scored 0.470–0.591 and the 6 unrelated ones 0.221–0.428, so the
# groups separate (on `bge-m3` they overlapped). This sits mid-gap, ~0.02 clear of each
# side: a missed hint costs nothing, and a wrong one invites a claim the user cannot
# back. 14 invented labels is a first reading; the labelled set decides (P10-10).
NEAR_MISS_THRESHOLD = float(os.environ.get("NEAR_MISS_THRESHOLD", "0.45"))

# How close a form's question must be to a stored one to be shown to the model as a
# candidate (P15-01). A recall filter, not the decision: the top CANDIDATES that pass
# go to the model, which picks one or says to ask. Read on 2026-12-12 on `voyage-4-lite`
# over 10 related and 10 unrelated question pairs: related scored 0.359–0.887 and
# unrelated 0.444–0.894. HR shorthand scores lowest ("Current CTC (in LPA)" against
# "What is your current annual compensation?" is 0.359; "Notice period" against "How
# soon can you join?" 0.394), while "Current employer" against "Previous employer" is
# 0.894. No line separates them, so this sits under the lowest related score seen and
# nearly every question reaches the model. Unmeasured beyond that sample.
ANSWER_MATCH_THRESHOLD = float(os.environ.get("ANSWER_MATCH_THRESHOLD", "0.35"))

type Vector = list[float]


class EmbeddingError(RuntimeError):
    """The embedding model did not answer, or answered with something unusable."""


class Embeddings:
    """Text in, vectors out, in the order given."""

    def __init__(
        self,
        model: str = EMBED_MODEL,
        api_key: str = VOYAGE_API_KEY,
        dimensions: int = EMBED_DIMS,
        attempts: int = EMBED_ATTEMPTS,
        timeout: float = EMBED_TIMEOUT,
    ) -> None:
        self.model = model
        self.dimensions = dimensions
        # The SDK's `max_retries` counts every try, the first included.
        self._client = voyageai.AsyncClient(
            api_key=api_key or None, max_retries=max(1, attempts), timeout=timeout
        )

    async def embed(self, texts: Sequence[str]) -> list[Vector]:
        if not texts:
            return []
        try:
            reply = await self._client.embed(
                list(texts), model=self.model, output_dimension=self.dimensions
            )
        except voyageai.error.VoyageError as error:
            raise EmbeddingError(
                f"embedding with {self.model} failed — {type(error).__name__}: {error}"
            ) from error
        vectors = [[float(value) for value in vector] for vector in reply.embeddings]

        if len(vectors) != len(texts):
            raise EmbeddingError(
                f"{self.model} returned {len(vectors)} vectors for {len(texts)} texts"
            )
        wrong = {len(vector) for vector in vectors} - {self.dimensions}
        if wrong:
            raise EmbeddingError(
                f"{self.model} returned {min(wrong)}-dimension vectors; "
                f"VOYAGE_EMBED_DIMS says {self.dimensions}"
            )
        return vectors


def cosine(a: Vector, b: Vector) -> float:
    # Normalised vectors are common but not promised, so the norms are computed
    # rather than assumed.
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def nearest(probe: Vector, candidates: Sequence[Vector]) -> tuple[int, float]:
    """Index and score of the candidate closest to `probe`; `(-1, 0.0)` when empty."""
    best_index, best_score = -1, 0.0
    for index, candidate in enumerate(candidates):
        score = cosine(probe, candidate)
        if score > best_score:
            best_index, best_score = index, score
    return best_index, best_score


# A first reading of where the threshold sits for the configured model: requirement
# labels a profile span really covers under other words, and labels it does not.
# Invented for this purpose and small on purpose — the labelled set decides (EV-07).
SPANS = [
    "Built a LangGraph multi-agent pipeline with tool orchestration and memory",
    "Shipped a RAG service over MongoDB with hybrid retrieval",
    "Ran red-team prompt-injection testing before every model release",
    "Deployed FastAPI services to AWS with Docker and GitHub Actions",
    "Led a team of five engineers through a platform migration",
    "Built dashboards in React and TypeScript for the operations team",
]
RELATED = [
    "agentic orchestration",
    "vector databases",
    "retrieval-augmented generation",
    "LLM security testing",
    "CI/CD pipelines",
    "cloud deployment",
    "people management",
    "frontend development",
]
UNRELATED = [
    "COBOL",
    "SAP ABAP",
    "embedded C firmware",
    "iOS development in Swift",
    "Salesforce administration",
    "mainframe batch scheduling",
]


if __name__ == "__main__":

    async def main() -> None:
        """Prints each label's best score in two groups. The threshold goes between
        them: above the highest unrelated score, at or below the lowest related one."""
        model = Embeddings()
        span_vectors = await model.embed(SPANS)
        print(f"model {EMBED_MODEL}, {EMBED_DIMS} dimensions, threshold {NEAR_MISS_THRESHOLD}")

        bounds: dict[str, tuple[float, float]] = {}
        for name, labels in (("related", RELATED), ("unrelated", UNRELATED)):
            scores = []
            for label, vector in zip(labels, await model.embed(labels), strict=True):
                index, score = nearest(vector, span_vectors)
                scores.append(score)
                flag = "NEAR" if score >= NEAR_MISS_THRESHOLD else "  — "
                print(f"{flag}  {score:.3f}  {name:9s} {label:32s} -> {SPANS[index][:44]}")
            bounds[name] = (min(scores), max(scores))

        low_related, high_unrelated = bounds["related"][0], bounds["unrelated"][1]
        print(f"related   {bounds['related'][0]:.3f} to {bounds['related'][1]:.3f}")
        print(f"unrelated {bounds['unrelated'][0]:.3f} to {bounds['unrelated'][1]:.3f}")
        if low_related > high_unrelated:
            print(f"the groups separate: a threshold in ({high_unrelated:.3f}, {low_related:.3f}]")
        else:
            print("the groups overlap: no threshold separates them on this sample")

    asyncio.run(main())
