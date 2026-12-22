"""CE-12 — pass/fail checks made in code before a posting is compared.

A gate may fail a posting only on something the posting said. And a gated posting must
never reach the compare call: that is the whole saving.
"""

from __future__ import annotations

from typing import Any

import pytest

from agents import matching
from agents.gates import authorization_unverified, check_gates, language_level
from agents.matching import AuthorizationRule, Brief, LanguageRule, Requirement, Risk

TARGETS = {"locations": ["India"], "workMode": "hybrid", "minExperience": 8}
INDIA = {"location": "Bengaluru, Karnataka", "country": "India", "cities": ["Bengaluru"]}
ABROAD = {"location": "Austin, TX", "country": "United States", "cities": ["Austin"]}


def brief(**fields: Any) -> Brief:
    return Brief(requirements=[], **fields)


def test_a_posting_inside_every_target_passes() -> None:
    assert check_gates(brief(minYears=10, workMode="hybrid"), INDIA, TARGETS) is None


def test_a_posting_that_states_nothing_passes() -> None:
    """Silence is not a mismatch: no place, no mode and no years is compared as before."""
    assert check_gates(brief(), {"location": ""}, TARGETS) is None


def test_an_unread_country_is_not_failed_on_its_city() -> None:
    assert check_gates(brief(), {"location": "Whitefield", "country": None}, TARGETS) is None


def test_a_posting_in_another_country_fails_on_location() -> None:
    gate = check_gates(brief(), ABROAD, TARGETS)

    assert gate is not None and gate.key == "gate-location"
    assert "Austin, TX" in gate.detail and "India" in gate.detail


def test_a_city_target_matches_as_a_whole_word() -> None:
    targets = {"locations": ["Pune"]}
    pune = {"location": "Pune, Maharashtra", "country": "India", "cities": ["Pune"]}
    assert check_gates(brief(), pune, targets) is None
    assert check_gates(brief(), INDIA, targets).key == "gate-location"


def test_a_picked_city_fails_the_rest_of_its_country() -> None:
    targets = {"locations": ["Pune, IN"], "locationTerms": ["Pune"]}
    pune = {"location": "Pune, Maharashtra", "country": "India", "cities": ["Pune"]}
    assert check_gates(brief(), pune, targets) is None
    gate = check_gates(brief(), INDIA, targets)
    assert gate.key == "gate-location" and "Pune, IN" in gate.detail


def test_a_different_work_mode_fails_only_when_the_posting_states_one() -> None:
    assert check_gates(brief(workMode="remote"), INDIA, TARGETS).key == "gate-work-mode"
    assert check_gates(brief(), INDIA | {"workMode": "on_site"}, TARGETS).key == "gate-work-mode"
    assert check_gates(brief(workMode="remote"), INDIA, {"workMode": None}) is None


def test_a_posting_below_the_minimum_experience_fails() -> None:
    gate = check_gates(brief(minYears=3), INDIA, TARGETS)

    assert gate.key == "gate-experience"
    assert "3+ years" in gate.detail and "8" in gate.detail
    assert check_gates(brief(minYears=8), INDIA, TARGETS) is None


def test_no_saved_targets_gate_nothing() -> None:
    assert check_gates(brief(minYears=1, workMode="remote"), ABROAD, {}) is None
    assert check_gates(brief(minYears=1, workMode="remote"), ABROAD, None) is None


# --- eligibility: work authorization -------------------------------------------

CLEARANCE = AuthorizationRule(
    kind="security_clearance", evidence="An active TS/SCI clearance is required."
)
CITIZEN = AuthorizationRule(kind="citizenship", evidence="Must be a U.S. citizen.")
NO_VISA = AuthorizationRule(kind="no_sponsorship", evidence="We are unable to sponsor visas.")
US = {"locations": ["United States"]}


def test_a_required_clearance_fails_only_when_you_said_you_hold_none() -> None:
    gate = check_gates(brief(authorization=[CLEARANCE]), ABROAD, US | {"securityClearance": False})

    assert gate.key == "gate-eligibility" and gate.title == "Needs a security clearance"
    assert "TS/SCI" in gate.detail
    assert (
        check_gates(brief(authorization=[CLEARANCE]), ABROAD, US | {"securityClearance": True})
        is None
    )
    assert check_gates(brief(authorization=[CLEARANCE]), ABROAD, US) is None


def test_a_citizenship_requirement_checks_your_citizenships() -> None:
    gate = check_gates(brief(authorization=[CITIZEN]), ABROAD, US | {"citizenships": ["India"]})

    assert gate.key == "gate-eligibility" and gate.title == "Needs United States citizenship"
    assert "Must be a U.S. citizen." in gate.detail and "India" in gate.detail
    us_citizen = US | {"citizenships": ["United States"]}
    assert check_gates(brief(authorization=[CITIZEN]), ABROAD, us_citizen) is None
    # Being allowed to work there is not citizenship.
    work_permit = US | {"citizenships": ["India"], "workCountries": ["United States"]}
    assert (
        check_gates(brief(authorization=[CITIZEN]), ABROAD, work_permit).key == "gate-eligibility"
    )


def test_no_sponsorship_fails_where_you_cannot_work() -> None:
    gate = check_gates(brief(authorization=[NO_VISA]), ABROAD, US | {"workCountries": ["India"]})

    assert (
        gate.key == "gate-eligibility" and gate.title == "Needs the right to work in United States"
    )
    for allowed in ({"workCountries": ["United States"]}, {"citizenships": ["United States"]}):
        assert check_gates(brief(authorization=[NO_VISA]), ABROAD, US | allowed) is None


def test_empty_authorization_preferences_gate_nothing() -> None:
    every_rule = brief(authorization=[CLEARANCE, CITIZEN, NO_VISA])
    assert check_gates(every_rule, ABROAD, US) is None
    assert check_gates(every_rule, ABROAD, {}) is None


def test_location_is_decided_before_eligibility() -> None:
    gate = check_gates(
        brief(authorization=[CLEARANCE]), ABROAD, TARGETS | {"securityClearance": False}
    )
    assert gate.key == "gate-location"


def test_silence_abroad_is_unverified_not_passed() -> None:
    risk = authorization_unverified(brief(), ABROAD, {"workCountries": ["India"]})

    assert risk.key == "risk-authorization-unverified"
    assert "United States" in risk.detail and "sponsorship" in risk.detail


def test_no_unverified_risk_where_you_can_work_or_said_nothing() -> None:
    assert authorization_unverified(brief(), INDIA, {"workCountries": ["India"]}) is None
    assert authorization_unverified(brief(), ABROAD, {}) is None
    # It spoke, so eligibility already ruled on it.
    assert (
        authorization_unverified(
            brief(authorization=[NO_VISA]), ABROAD, {"workCountries": ["India"]}
        )
        is None
    )


def test_a_stated_rule_with_no_country_is_flagged_as_unchecked() -> None:
    unknown = {"location": "Remote", "country": None}
    prefs = {"citizenships": ["India"]}

    assert check_gates(brief(authorization=[CITIZEN]), unknown, prefs) is None
    risk = authorization_unverified(brief(authorization=[CITIZEN]), unknown, prefs)
    assert risk.title == "Work authorization not checked" and "U.S. citizen" in risk.detail
    assert authorization_unverified(brief(authorization=[CLEARANCE]), unknown, prefs) is None


# --- languages ---------------------------------------------------------------

GERMAN = LanguageRule(name="German", level="fluent", evidence="Fluent German is required.")
ENGLISH = LanguageRule(name="English", level="C1", evidence="English at C1 level.")


def test_a_required_language_you_do_not_list_gates_the_posting() -> None:
    spoken = [{"name": "English", "level": "fluent"}]
    gate = check_gates(brief(languages=[GERMAN]), INDIA, {}, "", spoken)

    assert gate.key == "gate-language" and gate.title == "Needs German"
    assert "Fluent German is required." in gate.detail


def test_a_listed_language_passes_whatever_its_case() -> None:
    assert (
        check_gates(
            brief(languages=[GERMAN]), INDIA, {}, "", [{"name": "german", "level": "basic"}]
        )
        is None
    )


def test_no_languages_on_the_profile_gate_nothing() -> None:
    assert check_gates(brief(languages=[GERMAN]), INDIA, {}, "", []) is None


def test_a_level_above_yours_is_a_risk_not_a_gate() -> None:
    risk = language_level(
        brief(languages=[ENGLISH]), [{"name": "English", "level": "conversational"}]
    )

    assert risk.key == "risk-language-level" and "conversational" in risk.detail
    assert (
        language_level(brief(languages=[ENGLISH]), [{"name": "English", "level": "native"}]) is None
    )
    unknown = LanguageRule(name="English", level="good", evidence="Good English.")
    assert (
        language_level(brief(languages=[unknown]), [{"name": "English", "level": "basic"}]) is None
    )


# --- deal-breakers ----------------------------------------------------------

POSTING = "You will build agents. The role includes a weekly on-call rotation. Hybrid in Pune."


def test_a_deal_breaker_in_the_posting_gates_it_with_the_line() -> None:
    gate = check_gates(brief(), INDIA, {"dealBreakers": ["night shift", "on-call"]}, POSTING)

    assert gate.key == "gate-deal-breaker" and gate.title == "Deal-breaker: on-call"
    assert "weekly on-call rotation" in gate.detail


def test_a_deal_breaker_matches_whole_words_only() -> None:
    assert check_gates(brief(), INDIA, {"dealBreakers": ["call"]}, "Recall the callback.") is None
    assert check_gates(brief(), INDIA, {"dealBreakers": ["agent"]}, POSTING) is None


def test_no_deal_breakers_or_no_text_gate_nothing() -> None:
    assert check_gates(brief(), INDIA, {"dealBreakers": []}, POSTING) is None
    assert check_gates(brief(), INDIA, {"dealBreakers": ["on-call"]}) is None


# --- a gated posting is never compared ----------------------------------------


class FakeApi:
    def __init__(self, job: dict[str, Any], preferences: dict[str, Any]) -> None:
        self.job = {"id": "j1", "title": "Engineer", "company": "Acme", **job}
        self.preferences = preferences
        self.written: list[dict[str, Any]] = []
        self.asked_for_inventory = False

    async def get_job(self, job_id: str) -> dict[str, Any]:
        return self.job

    async def get_description_for_job(self, job_id: str) -> dict[str, Any]:
        return {"id": "d1", "jdText": "x"}

    async def get_profile(self) -> dict[str, Any]:
        return {"name": "A", "work": [], "skill": []}

    async def get_preferences(self) -> dict[str, Any]:
        return self.preferences

    async def get_skill_inventory(self) -> None:
        self.asked_for_inventory = True
        raise AssertionError("a gated posting built an inventory")

    async def write_match(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.written.append(payload)
        return payload


async def test_a_gated_posting_gets_a_match_without_a_model_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = FakeApi(ABROAD, TARGETS)
    monkeypatch.setattr(matching, "jobpilot_api", api)

    async def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("the model was called for a gated posting")

    monkeypatch.setattr(matching, "generate", refuse)
    posting = Brief(
        requirements=[
            Requirement(key="python", label="Python", kind="tech", mentions=2, evidence="Python")
        ]
    )

    match = await matching.rectify("j1", posting)

    assert match["gate"] == "gate-location"
    assert (match["score"], match["present"], match["missing"]) == (0, [], [])
    assert [risk["title"] for risk in match["risks"]] == ["Outside your locations"]
    # Nothing a model produced, so no model is named and nothing is offered to select.
    assert match["modelName"] is None
    assert not api.asked_for_inventory


async def test_an_ineligible_posting_is_gated_before_the_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = FakeApi(ABROAD, US | {"securityClearance": False})
    monkeypatch.setattr(matching, "jobpilot_api", api)
    monkeypatch.setattr(matching, "generate", refuse_model)

    match = await matching.rectify("j1", brief(authorization=[CLEARANCE]))

    assert match["gate"] == "gate-eligibility"
    assert [risk["title"] for risk in match["risks"]] == ["Needs a security clearance"]
    assert not api.asked_for_inventory


async def test_an_unverified_authorization_is_the_first_risk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = FakeApi(ABROAD, US | {"workCountries": ["India"]})
    monkeypatch.setattr(matching, "jobpilot_api", api)

    async def inventory(profile: dict[str, Any]) -> None:
        return None

    async def compare(*args: Any) -> tuple[list[Requirement], list[Requirement], list[Risk]]:
        return [], [], [Risk(key="seniority", title="Seniority mismatch", detail="d")]

    async def nothing(*args: Any) -> Any:
        return args[0] if args else None

    monkeypatch.setattr(matching, "ensure_inventory", inventory)
    monkeypatch.setattr(matching, "compare", compare)
    monkeypatch.setattr(matching, "embed_pending", nothing)
    monkeypatch.setattr(matching, "flag_near_misses", nothing)

    match = await matching.rectify("j1", brief())

    assert match.get("gate") is None
    assert [risk["key"] for risk in match["risks"]] == [
        "risk-authorization-unverified",
        "seniority",
    ]


async def refuse_model(*args: Any, **kwargs: Any) -> None:
    raise AssertionError("the model was called for a gated posting")


async def test_rectify_gates_on_a_deal_breaker_in_the_description(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    api = FakeApi(INDIA, {"dealBreakers": ["on-call"]})

    async def description(job_id: str) -> dict[str, Any]:
        return {"id": "d1", "jdText": POSTING}

    api.get_description_for_job = description
    monkeypatch.setattr(matching, "jobpilot_api", api)
    monkeypatch.setattr(matching, "generate", refuse_model)

    match = await matching.rectify("j1", brief())

    assert match["gate"] == "gate-deal-breaker"
    assert not api.asked_for_inventory
