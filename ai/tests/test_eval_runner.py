"""The eval runner's report: its usage arithmetic, how it prints, and the CLI's exit code.
The scoring itself, with the model faked, is in test_eval.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agents import matching
from agents.matching import BriefDraft
from config.llm import Call, Usage
from eval import runner
from eval.dataset import LabelledPosting, LabelledSet, LabelledVerdicts


def call(step: str, attempt: int = 1, prompt: int = 100, elapsed_ms: int = 1000) -> Call:
    return Call(
        step=step,
        model="local/model",
        version=1,
        attempt=attempt,
        prompt_tokens=prompt,
        cached_tokens=10,
        completion_tokens=20,
        elapsed_ms=elapsed_ms,
    )


def usage_of(*calls: Call) -> Usage:
    usage = Usage()
    for one in calls:
        usage.add(one, system_tokens=0)
    return usage


def report(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "postings": 4,
        "profiles": 2,
        "failures": [],
        "models": {"compare": "local/qwen", "brief": "local/qwen", "inventory": "local/qwen"},
        "promptVersions": {"brief": 3, "compare": 2},
        "rates": {"requirementRecall": 0.8, "wrongPresentRate": 0.1, "verdictAccuracy": None},
        "usage": {"callsPerPosting": 2.5, "promptTokensPerPosting": 4000},
    }
    return {**base, **overrides}


# --- usage per posting and per step -----------------------------------------------


def test_usage_is_divided_by_the_number_of_postings() -> None:
    usage = usage_of(call("BriefDraft"), call("Comparison", attempt=2), call("BriefDraft"))

    per = runner._usage(usage, postings=2)

    assert per["calls"] == 3
    assert per["callsPerPosting"] == 1.5
    assert per["promptTokensPerPosting"] == 150
    assert per["cachedTokensPerPosting"] == 15
    assert per["completionTokensPerPosting"] == 30
    assert per["secondsPerPosting"] == 1.5
    assert per["retryRate"] == pytest.approx(0.3333, abs=1e-4)


def test_no_calls_has_no_retry_rate_and_no_division_by_zero() -> None:
    per = runner._usage(Usage(), postings=0)

    assert per["retryRate"] is None
    assert per["callsPerPosting"] == 0


def test_steps_are_totalled_apart() -> None:
    usage = usage_of(
        call("BriefDraft", prompt=100), call("BriefDraft", attempt=2, prompt=50), call("Comparison")
    )

    steps = runner._steps(usage)

    assert set(steps) == {"BriefDraft", "Comparison"}
    assert steps["BriefDraft"]["calls"] == 2
    assert steps["BriefDraft"]["retries"] == 1
    assert steps["BriefDraft"]["promptTokens"] == 150
    assert steps["Comparison"]["retries"] == 0


# --- a labelled set that names a profile it does not hold ---------------------------


async def test_a_posting_labelled_for_an_unknown_profile_stops_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A labelling mistake, not a model failure: it must not be filed under `failures`."""

    async def generate(shape: Any, prompt: str, **kwargs: Any) -> BriefDraft:
        return BriefDraft(
            requirements=[], seniority=None, minYears=None, locationRule=None, workMode=None,
            experience=None, salary=None, jobType=None,
        )  # fmt: skip

    monkeypatch.setattr(matching, "generate", generate)
    labelled = LabelledSet(
        postings=[
            LabelledPosting(
                id="p1",
                jdText="We hire.",
                requirements=[],
                verdicts={"ghost": LabelledVerdicts()},
            )
        ]
    )

    with pytest.raises(ValueError, match="unknown profile ghost"):
        await runner.evaluate(labelled)


# --- printing --------------------------------------------------------------------


def test_a_report_alone_lists_every_measure() -> None:
    text = runner.render(report())

    lines = text.splitlines()
    assert lines[0] == "4 postings, 2 profiles — compare on local/qwen"
    assert lines[1] == "prompt versions: brief v3, compare v2"
    measured = [line.split()[0] for line in lines[2:]]
    assert measured == list(runner.COMPARED)
    # Unknown is printed as unknown, never as a zero that reads like a result.
    assert "verdictAccuracy" in text and text.count("n/a") == len(runner.COMPARED) - 4


def test_failed_postings_are_called_out() -> None:
    text = runner.render(report(failures=[{"posting": "p1", "error": "x"}]))
    assert "1 postings failed" in text


def test_a_baseline_with_the_same_prompts_and_models_says_so() -> None:
    assert "note: same prompt versions" in runner.render(report(), report())


def test_a_baseline_with_other_prompts_says_nothing_of_the_kind() -> None:
    older = report(promptVersions={"brief": 2, "compare": 2})
    assert "note:" not in runner.render(report(), older)


def test_changes_are_printed_signed() -> None:
    before = report(usage={"promptTokensPerPosting": 4000})
    after = report(usage={"promptTokensPerPosting": 3500})

    row = next(line for line in runner.render(after, before).splitlines() if "promptTokens" in line)
    assert row.split() == ["promptTokensPerPosting", "4000", "3500", "-500"]


@pytest.mark.parametrize(
    ("value", "signed", "shown"),
    [(None, False, "n/a"), (None, True, "n/a"), (0.75, False, "0.75"), (0.05, True, "+0.05"),
     (-3.0, True, "-3"), (0, True, "+0")],
)  # fmt: skip
def test_a_value_is_shown_compactly(value: float | None, signed: bool, shown: str) -> None:
    assert runner._show(value, signed=signed) == shown


# --- the command line --------------------------------------------------------------


@pytest.fixture
def evaluated(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """`main` with the labelled set and the model run replaced by a fixed report."""
    fixed = report()

    async def evaluate(labelled: LabelledSet) -> dict[str, Any]:
        return fixed

    monkeypatch.setattr(runner, "load", lambda path: LabelledSet(postings=[]))
    monkeypatch.setattr(runner, "evaluate", evaluate)
    return fixed


def test_a_run_writes_its_report_and_exits_zero(
    evaluated: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "reports" / "after.json"

    code = runner.main(["--data", str(tmp_path), "--out", str(out)])

    assert code == 0
    assert json.loads(out.read_text(encoding="utf-8")) == evaluated
    assert f"report written to {out}" in capsys.readouterr().out


def test_a_run_worse_than_its_baseline_exits_non_zero(
    evaluated: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = tmp_path / "before.json"
    baseline.write_text(json.dumps(report(rates={"requirementRecall": 0.95})), encoding="utf-8")

    code = runner.main(
        ["--data", str(tmp_path), "--out", str(tmp_path / "a.json"), "--baseline", str(baseline)]
    )

    assert code == 1
    assert "WORSE" in capsys.readouterr().out


def test_a_run_no_worse_than_its_baseline_exits_zero(
    evaluated: dict[str, Any], tmp_path: Path
) -> None:
    baseline = tmp_path / "before.json"
    baseline.write_text(json.dumps(report(rates={"requirementRecall": 0.5})), encoding="utf-8")

    code = runner.main(
        ["--data", str(tmp_path), "--out", str(tmp_path / "a.json"), "--baseline", str(baseline)]
    )

    assert code == 0


@pytest.mark.parametrize("argv", [[], ["--data", "x"], ["--out", "y"]])
def test_data_and_out_are_both_required(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exited:
        runner.main(argv)
    assert exited.value.code == 2
