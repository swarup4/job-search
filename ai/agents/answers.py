"""P15-01 — a form question the extension's word match missed, matched to a stored answer.

The bank is the user's own answers, typed once in the extension's panel. For each
question left unanswered, the stored questions closest in meaning are found by
embedding (`ANSWER_MATCH_THRESHOLD`, a recall filter), and the model sees only the
question and those few. It names the stored answer that answers the same question, or
none. It never writes an answer: the result is a key from the bank, and the extension
shows it as a suggestion the user has to accept.

Questions about the right to work, sponsorship and equal opportunity never reach the
model or a suggestion, in either direction: code decides those are the user's alone.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from agents.evidence import slug
from config.llm import UNTRUSTED_RULE, as_document, generate
from mcp_servers import jobpilot_api
from rag import ANSWER_MATCH_THRESHOLD, Embeddings, cosine

# Bumped when ANSWER_SYSTEM or the Pick shape changes.
ANSWER_VERSION = 1

MAX_QUESTIONS = 30
MAX_QUESTION_CHARS = 500
# A stored answer can be a paragraph; the model needs enough of it to see what it is about.
ANSWER_PREVIEW_CHARS = 300
# Five, not three: on `bge-m3` the right stored answer is often not the closest one
# ("Expected CTC" came fourth for "What are your salary expectations?").
CANDIDATES = 5
PICK_REPLY = 256

# Work authorisation, sponsorship, and the protected characteristics an equal-opportunity
# section asks about. Matched on the question's words, before any model sees it.
_SENSITIVE = re.compile(
    r"\b(authori[sz]\w*|sponsor\w*|visa|work permit|citizen\w*|nationality|immigration"
    r"|gender|sex|sexual|pronouns?|race|racial|ethnic\w*|caste|religio\w*|veteran|military"
    r"|disab\w*|handicap\w*|age|date of birth|dob|birth ?date|marital|pregnan\w*"
    r"|criminal|convict\w*|felony|equal (employment )?opportunit\w*|eeo|voluntary self)\b",
    re.IGNORECASE,
)

ANSWER_SYSTEM = f"""You match a question from a job application form to the applicant's own stored answers.

{UNTRUSTED_RULE}

You are given the form's question and a few stored questions, each with its key and the start
of the answer the applicant saved for it. Return the `key` of the stored answer that answers
the form's question as it is asked, or null.

- Null unless the stored question asks the same thing. A nearby topic is not enough: expected
  salary does not answer current salary, a GitHub URL does not answer a LinkedIn URL, years
  with one technology do not answer years with another.
- Null when the form's question asks for a different unit, period, place or count than the
  stored answer gives. A unit the stored question names and the form's question leaves open is
  not a difference.
- Never write an answer yourself. Only a key from the list, or null."""


class Pick(BaseModel):
    key: str | None = Field(default=None, max_length=120)


class Suggestion(BaseModel):
    question: str
    # The stored answer's key, or null: no stored answer fits, or the question is the
    # user's alone to answer.
    key: str | None = None
    answer: str | None = None
    reason: str


def sensitive(question: str) -> bool:
    return _SENSITIVE.search(question) is not None


def pick_prompt(question: str, candidates: list[dict[str, Any]]) -> str:
    stored = "\n".join(
        f"- key: {entry['key']}\n  question: {entry['question'][:MAX_QUESTION_CHARS]}\n"
        f"  answer begins: {entry['answer'][:ANSWER_PREVIEW_CHARS]}"
        for entry in candidates
    )
    return (
        f"{as_document('stored_answers', stored)}\n\n"
        f"{as_document('form_question', question[:MAX_QUESTION_CHARS])}\n\n"
        "Which stored answer answers the form's question?"
    )


async def suggest(questions: list[str]) -> list[Suggestion]:
    """One suggestion per question, in the order given."""
    asked = [question.strip() for question in questions[:MAX_QUESTIONS]]
    bank = [
        entry
        for entry in await jobpilot_api.get_answer_bank()
        if entry.get("answer") and not sensitive(entry["question"])
    ]
    open_questions = [q for q in dict.fromkeys(asked) if q and not sensitive(q)]
    if not bank or not open_questions:
        return [_without(question, bank) for question in asked]

    vectors = await Embeddings().embed(
        [entry["question"] for entry in bank] + [q[:MAX_QUESTION_CHARS] for q in open_questions]
    )
    stored, probes = vectors[: len(bank)], vectors[len(bank) :]

    picked: dict[str, Suggestion] = {}
    for question, probe in zip(open_questions, probes, strict=True):
        scored = sorted(
            ((cosine(probe, vector), entry) for vector, entry in zip(stored, bank, strict=True)),
            key=lambda pair: pair[0],
            reverse=True,
        )
        candidates = [
            entry for score, entry in scored[:CANDIDATES] if score >= ANSWER_MATCH_THRESHOLD
        ]
        if not candidates:
            picked[question] = Suggestion(question=question, reason="no stored answer is close")
            continue
        pick = await generate(
            Pick,
            pick_prompt(question, candidates),
            system=ANSWER_SYSTEM,
            max_tokens=PICK_REPLY,
            version=ANSWER_VERSION,
        )
        # Only a key the model was shown: anything else is a made-up answer.
        chosen = next(
            (entry for entry in candidates if pick.key and slug(entry["key"]) == slug(pick.key)),
            None,
        )
        picked[question] = (
            Suggestion(
                question=question,
                key=chosen["key"],
                answer=chosen["answer"],
                reason="stored answer to the same question",
            )
            if chosen
            else Suggestion(question=question, reason="no stored answer fits")
        )
    return [picked.get(question) or _without(question, bank) for question in asked]


def _without(question: str, bank: list[dict[str, Any]]) -> Suggestion:
    if sensitive(question):
        return Suggestion(question=question, reason="yours to answer")
    if not bank:
        return Suggestion(question=question, reason="the answer bank is empty")
    return Suggestion(question=question, reason="no question")
