"""The interview prep pack: likely questions, STAR outlines and honest gap answers.

Built one interview round at a time, after the job is scored, so asking for one never waits
for the others. Each round gets its questions and answers, from the posting itself, a few
topics per call, and the one other thing it needs. The technical and design rounds take what
they can from published question lists and pages first (question_bank.py), under their source;
the model writes only the topics those do not cover.

| round       | also builds                                         |
|-------------|-----------------------------------------------------|
| screening   | sourced facts about the company (research.py)       |
| technical   | an honest answer for each missing requirement       |
| design      | nothing                                             |
| behavioural | the candidate's own bullets as STAR stories         |

What comes back is checked the way matching checks:

| part      | kept when                                                          |
|-----------|--------------------------------------------------------------------|
| story     | its requirement is one the job states, and it names one of the     |
|           | profile's own bullets; the text shown is that bullet, not the      |
|           | model's, and the result is a span of it or left blank              |
| gap       | its requirement is one the match reported missing, and any figure  |
|           | in it is in the profile                                            |
| question  | its topic is one that was asked for, and it is not a repeat        |
| answer    | it does not speak as the candidate; about the candidate, it also   |
|           | states no figure of its own and names no missing requirement       |
| example   | it names one of the profile's own bullets, shown word for word     |

The model picks which bullet fits and never tells the story itself: asked to write one,
it invented projects and percentages at the candidate's real employers.
"""

from __future__ import annotations

import asyncio
import re
import sys
from typing import Any, Literal

from pydantic import BaseModel, Field

from agents.cleaning import clean_posting
from agents.evidence import flatten, occurrences, profile_corpus, slug, verified_span
from agents.inventory import ensure_inventory, render_candidate
from agents.question_bank import load_bank, search_glassdoor, search_web
from agents.research import Fact, research_company
from config.llm import DEFAULT, UNTRUSTED_RULE, GenerationError, as_document, generate
from mcp_servers import jobpilot_api
from mcp_servers.jobpilot_api.client import JobPilotApiError

# Bumped when a prompt below or the pack's shape changes; stored with every pack.
PREP_VERSION = 6

Round = Literal["screening", "technical", "design", "behavioural"]
# The pack's caps add up to more than generate's default reply.
PREP_REPLY_TOKENS = 3_072
# The profile's own bullets, newest role first, beside the candidate block.
EXPERIENCE_CHARS = 8_000
BULLET_CHARS = 300

# Few enough topics per call that the model covers each one and the reply fits.
TOPICS_PER_CALL = 4
QUESTIONS_REPLY_TOKENS = 3_072
# What each round covers for any job. The posting's own requirements open the technical one.
ROUND_TOPICS: dict[Round, list[str]] = {
    "screening": [
        "Background and motivation",
        "The company",
        "Salary, notice period and working arrangements",
    ],
    "technical": ["The main duties in this posting", "Debugging and problem solving"],
    "design": [
        "System design",
        "Scaling and reliability",
        "Databases and caching",
        "Security and data protection",
    ],
    "behavioural": ["Teamwork and leadership", "Conflict and feedback", "Ownership and delivery"],
}
# Rounds about the candidate, where an answer can put words in their mouth.
PERSONAL_ROUNDS: set[Round] = {"screening", "behavioural"}
# "I" but not "I/O".
_AS_CANDIDATE = re.compile(r"\bI\b(?!/)|\b(?:[Mm]y|[Mm]yself)\b")


class StoryDraft(BaseModel):
    requirement: str = Field(max_length=80)
    bullet: str = Field(max_length=10)
    result: str = Field(max_length=200)


class GapDraft(BaseModel):
    requirement: str = Field(max_length=80)
    answer: str = Field(max_length=300)


class QuestionDraft(BaseModel):
    question: str = Field(max_length=300)
    answer: str = Field(max_length=700)
    bullet: str = Field(max_length=10)


class TopicDraft(BaseModel):
    topic: str = Field(max_length=80)
    questions: list[QuestionDraft] = Field(max_length=4)


class QuestionsDraft(BaseModel):
    topics: list[TopicDraft] = Field(max_length=TOPICS_PER_CALL)


class PrepDraft(BaseModel):
    stories: list[StoryDraft] = Field(max_length=5)
    gaps: list[GapDraft] = Field(max_length=4)


PREP_SYSTEM = f"""You prepare a candidate for an interview for one job.

{UNTRUSTED_RULE}

You are given: `experience` (their own bullets, each with an id), `candidate` (their skill inventory and a short profile), `job` (title and company), `present` (requirements their profile shows) and `missing` (requirements it does not).

- `stories`: at most 5, one per `present` requirement, most important first. `requirement` is the requirement's label unchanged. `bullet` is the id of the `experience` bullet that best shows it; use a different bullet for each story, and leave a requirement out when no bullet shows it. `result` is the outcome that bullet states, copied VERBATIM from it, or empty when it states none.
- `gaps`: at most 4, one per `missing` requirement. `answer` is an honest reply: what the candidate has that is nearest, and how they would close the gap. Never claim the missing skill."""


_QUESTIONS_INPUT = f"""{UNTRUSTED_RULE}

You are given: `posting` (the job description), `company` (facts about the employer, or none), `job` (title and company), `experience` (the candidate's own bullets, each with an id, or none) and `topics` (one per line).

Return one entry per topic, in the order given, with `topic` copied unchanged. Write 4 `questions` for each. A `question` is one short sentence that asks one thing, as an interviewer would say it aloud."""

KNOWLEDGE_SYSTEM = f"""You write the technical questions for one job interview, with their correct answers.

{_QUESTIONS_INPUT}

The 4 questions of a topic, in this order:
1. A fundamentals question on the topic alone, such as "What is the difference between X and Y?".
2. How a part of it works inside, or why it behaves as it does.
3. What goes wrong with it in production, or when not to use it.
4. A scenario from this posting's duties. Only this one mentions the posting's product.
Name another technology only when the topic itself needs it. Ask about the subject, never about the candidate's past: no "How do you", "your experience" or "Describe a time". Pitch them at the seniority the posting asks for.

- `answer`: 2 to 4 sentences that teach the correct answer: the facts, the trade-off, and the choice to make. Write about the technology. Never use "I", "my" or "we".
- `bullet`: always empty."""

PERSONAL_SYSTEM = f"""You write the HR and behavioural questions for one job interview, with advice on answering them.

{_QUESTIONS_INPUT}

Ask what a recruiter or a manager asks about the person: motives, choices, people, and situations that begin "Tell me about a time". Do not ask how a technology works, and do not list technologies.

- `answer`: 2 or 3 sentences of advice that start with a verb such as "Describe" or "Explain": what to cover, and what the interviewer listens for. Never use "I" or "my", and never state what the candidate has done, achieved or knows.
- `bullet`: the id of the `experience` bullet that would support an answer, or empty when none clearly does."""


class NotScored(RuntimeError):
    """No match to prepare from: the job has not been scored, or it was set aside."""


async def build_prep(job_id: str, stage: Round) -> dict[str, Any]:
    """Build one round for one job and store it beside the rounds built before."""
    job = await jobpilot_api.get_job(job_id)
    try:
        match = await jobpilot_api.get_match(job_id)
    except JobPilotApiError as error:
        if error.status == 404:
            raise NotScored("analyze this job first: the pack is built from its match") from error
        raise
    if match.get("gate"):
        raise NotScored("this job was set aside before scoring, so there is nothing to prepare")

    profile = await jobpilot_api.get_profile()
    present = [item["label"] for item in match.get("present", [])]
    missing = [item["label"] for item in match.get("missing", [])]

    facts: list[Fact] = []
    extra: dict[str, Any] = {}
    if stage == "screening":
        research = await research_company(job)
        facts = research.facts
        extra = {"research": [fact.model_dump() for fact in facts], "researchNote": research.note}
    elif stage == "technical":
        gaps: list[dict[str, str]] = []
        if missing:
            inventory = await ensure_inventory(profile)
            candidate = render_candidate(inventory.skills, profile)
            gaps = (await _own_evidence(profile, candidate, job, [], missing))["gaps"]
        extra = {"gaps": gaps}
    elif stage == "behavioural":
        stories: list[dict[str, str]] = []
        if present:
            stories = (await _own_evidence(profile, "(none)", job, present, []))["stories"]
        extra = {"stories": stories}

    description = await jobpilot_api.get_description_for_job(job_id)
    posting = clean_posting((description or {}).get("jdText") or "").text
    groups = await likely_questions(stage, job, posting, facts, profile, present, missing)
    if not groups:
        raise GenerationError("the model wrote no usable questions for this round; try again")
    return await jobpilot_api.store_prep(
        job_id,
        {
            **extra,
            "questionGroups": groups,
            "modelName": DEFAULT.provenance,
            "promptVersion": PREP_VERSION,
        },
    )


async def _own_evidence(
    profile: dict[str, Any],
    candidate: str,
    job: dict[str, Any],
    present: list[str],
    missing: list[str],
) -> dict[str, Any]:
    draft = await generate(
        PrepDraft,
        prep_prompt(profile, candidate, job, present, missing),
        system=PREP_SYSTEM,
        max_tokens=PREP_REPLY_TOKENS,
        endpoint=DEFAULT,
        version=PREP_VERSION,
    )
    return verified_pack(draft, profile, present, missing)


async def likely_questions(
    stage: Round,
    job: dict[str, Any],
    posting: str,
    facts: list[Fact],
    profile: dict[str, Any],
    present: list[str],
    missing: list[str],
) -> list[dict[str, Any]]:
    """Questions with answers for every topic of one round, in order. Published ones are used as they are, and the model writes the rest: a topic it skips, or mostly answers badly, is asked for once more."""
    stated = [*present, *missing] if stage == "technical" else []
    topics: dict[str, str] = {}
    for topic in [*stated, *ROUND_TOPICS[stage]]:
        topics.setdefault(slug(topic), topic)

    personal = stage in PERSONAL_ROUNDS
    bullets = experience(profile)
    known = _figures(
        flatten(" ".join([profile_corpus(profile), posting, *(fact.fact for fact in facts)]))
    )
    found: dict[str, list[dict[str, str]]] = {}
    seen: set[str] = set()
    reported: list[dict[str, Any]] = []
    if not personal:
        bank = await load_bank()
        company = job.get("company") or ""
        reported = bank.reported_at(company, stage)
        if stage == "technical" and (asked := await search_glassdoor(company)):
            topic = f"Asked at {company[:40]}, from Glassdoor"
            reported.insert(0, {"round": stage, "topic": topic, "questions": asked})
        used: set[str] = set()
        for key, topic in topics.items():
            if published := bank.on_topic(topic, used):
                found[key] = published
                used.update(item["question"] for item in published)
        # Only the job's skills are searched for: the general topics are asked about its product.
        skills = [key for key in topics if key in {slug(label) for label in stated} - set(found)]
        for key, pages in zip(
            skills, await asyncio.gather(*(search_web(topics[key]) for key in skills)), strict=True
        ):
            if pages:
                found[key] = pages
                used.update(item["question"] for item in pages)
        seen = {flatten(question) for question in used}
    for last_try in (False, True):
        left = [key for key in topics if key not in found]
        for start in range(0, len(left), TOPICS_PER_CALL):
            batch = left[start : start + TOPICS_PER_CALL]
            draft = await generate(
                QuestionsDraft,
                questions_prompt(
                    job, posting, facts, bullets if personal else {}, [topics[key] for key in batch]
                ),
                system=PERSONAL_SYSTEM if personal else KNOWLEDGE_SYSTEM,
                max_tokens=QUESTIONS_REPLY_TOKENS,
                endpoint=DEFAULT,
                version=PREP_VERSION,
            )
            for group in draft.topics:
                key = slug(group.topic)
                if key not in batch or key in found:
                    continue
                fresh: list[dict[str, str]] = []
                for item in group.questions:
                    question = " ".join(item.question.split())
                    repeats = seen | {flatten(kept["question"]) for kept in fresh}
                    if not question or flatten(question) in repeats:
                        continue
                    answer = " ".join(item.answer.split())
                    if _AS_CANDIDATE.search(answer) or (
                        personal
                        and (
                            _figures(answer) - known
                            or any(occurrences(label, flatten(answer)) for label in missing)
                        )
                    ):
                        answer = ""
                    place, bullet = bullets.get(item.bullet.strip().lower(), ("", ""))
                    example = f"{place}: {bullet}" if personal and bullet else ""
                    fresh.append({"question": question, "answer": answer, "example": example})
                unanswered = sum(not item["answer"] for item in fresh)
                if fresh and (last_try or unanswered * 2 < len(fresh)):
                    found[key] = fresh
                    seen.update(flatten(item["question"]) for item in fresh)
    return [
        {"round": stage, "topic": topic, "questions": found[key]}
        for key, topic in topics.items()
        if key in found
    ] + reported


def questions_prompt(
    job: dict[str, Any],
    posting: str,
    facts: list[Fact],
    bullets: dict[str, tuple[str, str]],
    topics: list[str],
) -> str:
    """The posting first and the topics last, so a model server reuses all but the topics."""
    return "\n\n".join(
        [
            as_document("posting", posting or "(none)"),
            as_document("company", "\n".join(fact.fact for fact in facts) or "(none)"),
            as_document("job", f"{job.get('title', '')} at {job.get('company', '')}"),
            as_document("experience", _bullet_lines(bullets)),
            as_document("topics", "\n".join(topics)),
        ]
    )


def _bullet_lines(bullets: dict[str, tuple[str, str]]) -> str:
    return "\n".join(f"{key} [{at}] {text}" for key, (at, text) in bullets.items()) or "(none)"


def experience(profile: dict[str, Any]) -> dict[str, tuple[str, str]]:
    """Every bullet the user wrote, by id: where it was, and the bullet itself."""
    found: list[tuple[str, str]] = []
    for job in profile.get("work") or []:
        place = f"{job.get('title', '')} at {job.get('company', '').strip()}"
        found += [(place, bullet) for bullet in job.get("bullets") or []]
        for project in job.get("projects") or []:
            within = f"{place}, {project.get('name', '')}"
            found += [(within, bullet) for bullet in project.get("bullets") or []]

    kept: dict[str, tuple[str, str]] = {}
    room = EXPERIENCE_CHARS
    for place, bullet in found:
        cut = " ".join(bullet.split())
        if len(cut) > BULLET_CHARS:
            cut = cut[: BULLET_CHARS - 1].rsplit(" ", 1)[0] + "…"
        room -= len(place) + len(cut) + 12
        if cut and room >= 0:
            kept[f"b{len(kept) + 1}"] = (place, cut)
    return kept


def prep_prompt(
    profile: dict[str, Any],
    candidate: str,
    job: dict[str, Any],
    present: list[str],
    missing: list[str],
) -> str:
    """The candidate block first, so a model server can reuse it across calls."""
    return "\n\n".join(
        [
            as_document("candidate", candidate),
            as_document("experience", _bullet_lines(experience(profile))),
            as_document("job", f"{job.get('title', '')} at {job.get('company', '')}"),
            as_document("present", "\n".join(present) or "(none)"),
            as_document("missing", "\n".join(missing) or "(none)"),
        ]
    )


def _figures(text: str) -> set[str]:
    """Numbers standing on their own, with their unit: "40%" is not "40k", and the 8 in
    "K8s" is not a figure."""
    return set(re.findall(r"(?<![a-z0-9])\d+(?:[.,]\d+)*[%km]?", text.lower()))


def verified_pack(
    draft: PrepDraft, profile: dict[str, Any], present: list[str], missing: list[str]
) -> dict[str, Any]:
    corpus = flatten(profile_corpus(profile))
    stated = {slug(label): label for label in [*present, *missing]}
    gaps_allowed = {slug(label): label for label in missing}

    stories: list[dict[str, str]] = []
    told: set[str] = set()
    bullets = experience(profile)
    for story in draft.stories:
        key = slug(story.requirement)
        place, bullet = bullets.get(story.bullet.strip().lower(), ("", ""))
        if key not in stated or key in told or not bullet:
            continue
        told.add(key)
        result = verified_span(story.result, flatten(bullet)) or ""
        # Most of the bullet over again is not an outcome.
        if len(result) > 0.6 * len(bullet):
            result = ""
        # One story per bullet.
        del bullets[story.bullet.strip().lower()]
        stories.append(
            {
                "requirement": stated[key],
                "situation": place[:200],
                "action": bullet,
                "result": result,
                "evidence": bullet,
            }
        )

    gaps: list[dict[str, str]] = []
    answered: set[str] = set()
    for gap in draft.gaps:
        key = slug(gap.requirement)
        invented = _figures(gap.answer) - _figures(corpus)
        if key in gaps_allowed and key not in answered and gap.answer.strip() and not invented:
            answered.add(key)
            gaps.append({"requirement": gaps_allowed[key], "answer": gap.answer.strip()})

    return {"stories": stories, "gaps": gaps}


if __name__ == "__main__":
    # `python -m agents.interview <token> <job id>` builds and stores the screening round.
    jobpilot_api.set_token(sys.argv[1])
    print(asyncio.run(build_prep(sys.argv[2], "screening")))
