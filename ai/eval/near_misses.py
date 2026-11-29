"""Where `NEAR_MISS_THRESHOLD` belongs for the configured embedding model. (EV-07)

    cd ai
    uv run python -m eval.near_misses --data eval/data --out eval/reports/near-misses.json

Each labelled-missing requirement is embedded against its profile's chunks, cut the way
the server cuts them, and its best cosine is kept. The report shows how far apart the
labelled near misses and the other missing requirements sit, and what every threshold
would flag. Labels come from the set, not from a model's verdicts, so only the
embedding model is measured: no generation model, no server, no database.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agents.evidence import slug
from eval.dataset import LabelledSet, load
from eval.metrics import threshold_sweep
from rag.embeddings import NEAR_MISS_THRESHOLD, Embeddings, Vector, cosine
from rag.indexing import EMBED_BATCH

# The server's limits in `modules/resume_chunk/models.py`; a cosine is only comparable
# to production when the chunks are the same text.
MIN_CHUNK_CHARS = 3
MAX_CHUNK_CHARS = 2_000

THRESHOLDS = [round(0.30 + step / 100, 2) for step in range(51)]


def profile_chunks(profile: dict[str, Any]) -> list[str]:
    """The texts `server/modules/profile/chunking.py` stores, in the same order."""
    texts: list[str] = []
    personal = profile.get("profile") or {}
    texts += [personal.get("headline"), personal.get("summary")]
    texts += [f"{item.get('name')} ({item.get('level')})" for item in personal.get("languages", [])]
    for role in profile.get("work", []):
        texts.append(f"{role.get('title')} at {role.get('company')}")
        texts += role.get("bullets", [])
        for project in role.get("projects", []):
            texts += project.get("bullets", [])
    for group in profile.get("skill", []):
        texts += group.get("items", [])
    texts += [
        f"{item.get('name')} — {item.get('issuer')}" for item in profile.get("certification", [])
    ]
    texts += [
        f"{item.get('degree')}, {item.get('institution')}" for item in profile.get("education", [])
    ]

    chunks: list[str] = []
    for text in texts:
        cleaned = " ".join((text or "").split())
        if len(cleaned) >= MIN_CHUNK_CHARS:
            chunks.append(cleaned[:MAX_CHUNK_CHARS])
    return chunks


async def _embed_all(model: Embeddings, texts: set[str]) -> dict[str, Vector]:
    ordered = sorted(texts)
    vectors: dict[str, Vector] = {}
    for start in range(0, len(ordered), EMBED_BATCH):
        batch = ordered[start : start + EMBED_BATCH]
        vectors.update(zip(batch, await model.embed(batch), strict=True))
    return vectors


async def measure(labelled: LabelledSet, model: Embeddings | None = None) -> dict[str, Any]:
    model = model or Embeddings()
    chunks = {item.id: profile_chunks(item.profile) for item in labelled.profiles}

    pairs: list[tuple[str, str, str, bool]] = []
    for posting in labelled.postings:
        for profile_id, verdicts in posting.verdicts.items():
            if profile_id not in chunks:
                raise ValueError(
                    f"posting {posting.id} is labelled for unknown profile {profile_id}"
                )
            near = {slug(label) for label in verdicts.nearMisses}
            pairs += [
                (posting.id, profile_id, label, slug(label) in near) for label in verdicts.missing
            ]

    texts = {label for *_, label, _ in pairs} | {
        text for items in chunks.values() for text in items
    }
    vectors = await _embed_all(model, texts)

    scored: list[dict[str, Any]] = []
    for posting_id, profile_id, label, related in pairs:
        best_text, best_score = "", 0.0
        for text in chunks[profile_id]:
            score = cosine(vectors[label], vectors[text])
            if score > best_score:
                best_text, best_score = text, score
        scored.append(
            {
                "posting": posting_id,
                "profile": profile_id,
                "label": label,
                "related": related,
                "score": round(best_score, 4),
                "nearest": best_text[:200],
            }
        )

    related_scores = [row["score"] for row in scored if row["related"]]
    unrelated_scores = [row["score"] for row in scored if not row["related"]]
    sweep = threshold_sweep(related_scores, unrelated_scores, THRESHOLDS)
    clean = [row for row in sweep if row["flaggedUnrelated"] == 0 and row["flaggedRelated"]]
    return {
        "ranAt": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": model.model,
        "currentThreshold": NEAR_MISS_THRESHOLD,
        "related": _spread(related_scores),
        "unrelated": _spread(unrelated_scores),
        "separated": bool(related_scores and unrelated_scores)
        and min(related_scores) > max(unrelated_scores),
        # The lowest line that gives no wrong hint: a missed hint costs nothing, a wrong
        # one invites a claim the user cannot back.
        "lowestCleanThreshold": clean[0] if clean else None,
        "sweep": sweep,
        "scores": sorted(scored, key=lambda row: -row["score"]),
    }


def _spread(scores: list[float]) -> dict[str, float | int | None]:
    if not scores:
        return {"count": 0, "min": None, "max": None, "mean": None}
    return {
        "count": len(scores),
        "min": min(scores),
        "max": max(scores),
        "mean": round(sum(scores) / len(scores), 4),
    }


def render(report: dict[str, Any]) -> str:
    related, unrelated = report["related"], report["unrelated"]
    lines = [
        f"model {report['model']}, current threshold {report['currentThreshold']}",
        f"  near misses     {related['count']:>4}  {related['min']} – {related['max']}  mean {related['mean']}",
        f"  other missing   {unrelated['count']:>4}  {unrelated['min']} – {unrelated['max']}  mean {unrelated['mean']}",
        "  separated" if report["separated"] else "  the two groups overlap",
    ]
    clean = report["lowestCleanThreshold"]
    if not related["count"] or not unrelated["count"]:
        lines[-1] = "  nothing to compare: the set needs both near misses and other missing labels"
    elif clean is None:
        lines.append("  no threshold flags a near miss without also flagging an unrelated one")
    else:
        lines.append(
            f"  lowest threshold with no wrong hint: {clean['threshold']} "
            f"(keeps {clean['flaggedRelated']} of {related['count']}, recall {clean['recall']})"
        )
    current = next(
        (
            row
            for row in report["sweep"]
            if row["threshold"] == round(report["currentThreshold"], 2)
        ),
        None,
    )
    if current is not None:
        lines.append(
            f"  at the current threshold: {current['flaggedRelated']} right, "
            f"{current['flaggedUnrelated']} wrong"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--data", type=Path, required=True, help="a labelled set: file or folder")
    parser.add_argument("--out", type=Path, required=True, help="where to write the report")
    args = parser.parse_args(argv)

    report = asyncio.run(measure(load(args.data)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(render(report))
    print(f"report written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
