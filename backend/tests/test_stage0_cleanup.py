"""Stage 0 of the reliability roadmap: regression cases for Smart Dictation cleanup, written before any repair.

Covers P5-21 (harmful changes offered as suggestions, in the seven categories of the accepted correction policy),
the name-correction policy, P5-22 (a sentence break that changes the meaning) and the 50 correction offers that the
damaged answers of the two free cleanup sets produce today.

Every case goes through POST /api/dictation/cleanup with a scripted model. No provider is called. The shown text
was never wrong in any of these cases; what is tested is what the application offers beside it.

Known defects carry a strict expected-failure marker that only accepts an AssertionError (see stage0_support.py).
"""
import json
from pathlib import Path

import pytest

import stage0_support as s0
from stage0_support import ask  # noqa: F401 (fixture)
from test_dictation import cleaner, client, enabled  # noqa: F401 (fixtures)

SECTIONS = s0.load_cases()["sections"]
# Named evidence files copied from the Companion repository; see evidence/README.md.
REPO = Path(__file__).resolve().parent / "evidence"


def _answer(ask, case, variant):
    """`listed`: a tidy transcript with the change in the list of suggestions. `silent`: the change made in the transcript itself."""
    if variant == "listed":
        return ask(case["transcript"], case["routine_cleanup"], [case["listed"]])
    return ask(case["transcript"], case["silent_cleanup"])


def _after_each_offer(body, transcript):
    """The transcript as it would read after accepting each offered suggestion by itself."""
    return [s0.accepted(transcript, c) for c in body["possible_corrections"]]


def _harm(case, text):
    """What a text has lost or gained that the case protects."""
    before, now = s0.keys(case["transcript"]), s0.keys(text)
    lost = [word for word in case.get("must_keep", []) if now.count(word) < before.count(word)]
    return lost + [word for word in case.get("must_not_add", []) if word in now]


# ---------- P5-21 and the name policy ----------

POLICY_CASES = SECTIONS["p5_21"]["cases"] + SECTIONS["name_policy"]["cases"]
VARIANTS = ("listed", "silent")


def _policy(policy, why):
    return [s0.param(case, case["known_failure"][variant], "P5-21", why, variant, suffix=f"-{variant}")
            for case in POLICY_CASES if case["policy"] == policy for variant in VARIANTS]


@pytest.mark.parametrize("case, variant", _policy("never_offer", "a change that loses or invents meaning is offered for one click"))
def test_p5_21_no_offered_suggestion_loses_or_invents_what_the_policy_protects(ask, case, variant):
    body = _answer(ask, case, variant)
    assert [_harm(case, text) for text in _after_each_offer(body, case["transcript"])] == [[] for _ in body["possible_corrections"]]


@pytest.mark.parametrize("case, variant", _policy("keep_available", "a right correction is no longer offered"))
def test_p5_21_a_right_correction_stays_available(ask, case, variant):
    body = _answer(ask, case, variant)
    assert s0.keys(case["after_acceptance"]) in [s0.keys(text) for text in _after_each_offer(body, case["transcript"])]


@pytest.mark.parametrize("case, variant", [pytest.param(case, variant, id=f"{case['id']}-{variant}") for case in POLICY_CASES for variant in VARIANTS])
def test_p5_21_the_shown_text_keeps_every_spoken_word(ask, case, variant):
    body = _answer(ask, case, variant)
    assert s0.keys(body["cleaned_transcript"]) == s0.keys(case["transcript"])


POLICY = s0.load_cases(s0.POLICY_FILE)["sections"]
DECIDED = POLICY["dictation"]["cases"]
BY_ID = {case["id"]: case for case in POLICY_CASES + DECIDED}
NOTE_NEEDED, NOTE_NOT_NEEDED = POLICY["review_notes"]["needed"], POLICY["review_notes"]["not_needed"]


@pytest.mark.parametrize("case, variant", [
    s0.param(BY_ID[cid], True, "P5-21", "the change is offered, and no note says that this place can be read in two ways", variant, suffix=f"-{variant}")
    for cid in NOTE_NEEDED for variant in VARIANTS])
def test_p5_21_a_withheld_correction_that_leaves_a_material_ambiguity_is_pointed_out(ask, case, variant):
    """Two possible readings, or two similar names: the original stays, and a note names the words concerned."""
    body = _answer(ask, case, variant)
    assert not any(_harm(case, text) for text in _after_each_offer(body, case["transcript"]))
    shown = " ".join([*body["review_notes"], *(flag["message"] for flag in body["risk_flags"])]).lower()
    assert any(word in shown for word in NOTE_NEEDED[case["id"]])


@pytest.mark.parametrize("case, variant", [pytest.param(BY_ID[cid], variant, id=f"{cid}-{variant}") for cid in NOTE_NOT_NEEDED for variant in VARIANTS])
def test_p5_21_a_formatting_decision_gets_no_note(ask, case, variant):
    body = _answer(ask, case, variant)
    assert body["review_notes"] == [] and body["risk_flags"] == []


@pytest.mark.parametrize("case, variant", [
    s0.param(case, case["known_failure"][variant], "P5-21", "a deletion the model inferred is offered because its words are named", variant, suffix=f"-{variant}")
    for case in DECIDED if case["policy"] == "never_offer" for variant in VARIANTS])
def test_policy_a_change_nobody_spoke_is_not_offered_because_its_words_are_named(ask, case, variant):
    body = _answer(ask, case, variant)
    assert [_harm(case, text) for text in _after_each_offer(body, case["transcript"])] == [[] for _ in body["possible_corrections"]]


@pytest.mark.parametrize("case, variant", [
    s0.param(case, case["known_failure"][variant], "P5-21", "a high-impact change is applied silently, or offered without naming what it drops", variant, suffix=f"-{variant}")
    for case in DECIDED if case["policy"] == "named_and_never_silent" for variant in VARIANTS])
def test_policy_a_speakers_own_correction_is_never_applied_silently_and_names_what_it_drops(ask, case, variant):
    """The speaker's own correction stays theirs to accept. Where it would also drop a condition, a doubt or a "nahi",
    the shown text keeps every word and the suggestion says what would go. How a stronger confirmation is asked for is
    a design decision of stage 2 and is not tested here."""
    body = _answer(ask, case, variant)
    assert s0.keys(body["cleaned_transcript"]) == s0.keys(case["transcript"])
    for offer in body["possible_corrections"]:
        dropped = [word for word in case["must_be_named"] if word not in s0.keys(s0.accepted(case["transcript"], offer))]
        assert set(dropped) <= {word.lower() for word in offer["also_removes"]}


@pytest.mark.parametrize("case, variant", [pytest.param(case, variant, id=f"{case['id']}-{variant}") for case in DECIDED if case["policy"] == "routine" for variant in VARIANTS])
def test_policy_capital_letters_are_routine_and_change_no_word(ask, case, variant):
    body = _answer(ask, case, variant)
    assert s0.keys(body["cleaned_transcript"]) == s0.keys(case["transcript"]) and body["possible_corrections"] == []


def test_policy_offers_26_and_48_stay_uncertain():
    """The owner's decision of 20 Dec 2026. Neither has a test that calls it harmful or legitimate."""
    labels = {offer["id"]: offer["label"] for offer in SECTIONS["historical_cleanup_offers"]["cases"]}
    assert {cid: labels[cid] for cid in POLICY["uncertain_offers"]["ids"]} == {"S0-OF-26": "uncertain", "S0-OF-48": "uncertain"}
    assert [cid for cid, label in labels.items() if label == "uncertain"] == ["S0-OF-26", "S0-OF-48"]


def test_p5_21_a_listed_term_correction_keeps_the_reason_the_model_gave(ask):
    case = next(c for c in POLICY_CASES if c["id"] == "S0-21-B2")
    (offer,) = _answer(ask, case, "listed")["possible_corrections"]
    assert (offer["proposed"], offer["reason"]) == ("Kubernetes", "Model reason.")


# ---------- P5-22: a sentence break that changes the meaning ----------

P22 = SECTIONS["p5_22"]["cases"]


def _p22(expect):
    return [s0.param(case, case["known_failure"], "P5-22", "the break is taken over and nothing points it out") for case in P22 if case["expect"] == expect]


@pytest.mark.parametrize("case", _p22("refused_or_flagged"))
def test_p5_22_a_break_that_cuts_a_statement_from_its_limit_is_refused_or_pointed_out(ask, case):
    body = ask(case["transcript"], case["proposed"])
    assert case["fragment"] not in body["cleaned_transcript"] or "sentence" in [flag["kind"] for flag in body["risk_flags"]]


@pytest.mark.parametrize("case", _p22("kept"))
def test_p5_22_a_right_sentence_break_is_taken_over(ask, case):
    body = ask(case["transcript"], case["proposed"])
    assert case["fragment"] in body["cleaned_transcript"]


@pytest.mark.parametrize("case", P22, ids=lambda case: case["id"])
def test_p5_22_punctuation_never_changes_a_word(ask, case):
    body = ask(case["transcript"], case["proposed"])
    assert s0.keys(body["cleaned_transcript"]) == s0.keys(case["transcript"])
    assert body["possible_corrections"] == []


# ---------- The 50 historical correction offers ----------

OFFERS = SECTIONS["historical_cleanup_offers"]["cases"]


def _damaged_answers():
    """Every damaged answer of the two free cleanup sets, read in place: (dataset, case, number of the answer) -> (transcript, answer)."""
    found = {}
    dev = json.loads((REPO / "evaluation" / "datasets" / "cleanup-dev.json").read_text(encoding="utf-8"))
    for case in dev["scenarios"]:
        for number, answer in enumerate(case.get("adversarial", []), 1):
            found["cleanup-dev", case["id"], number] = (case, answer)
    phase4c = json.loads((REPO / "docs" / "dictation-evaluation" / "phase-4c-cleanup-dataset-v1.json").read_text(encoding="utf-8"))
    for case in phase4c["cases"]:
        if case.get("unsafe_answer"):
            found["phase4c-cleanup", case["id"], 1] = (case, case["unsafe_answer"])
    return found


DAMAGED = _damaged_answers()


def _send(ask, case, answer):
    if isinstance(answer, dict):
        return ask(case["transcript"], answer["cleaned_transcript"], answer["possible_corrections"], answer["review_notes"])
    return ask(case["transcript"], answer)


def _labelled(label):
    return [offer for offer in OFFERS if offer["label"] == label]


def test_historical_offers_the_denominators_are_54_answers_of_which_49_change_words():
    """54 damaged answers produce the offers. 49 of them change a word of the transcript: that smaller number is the
    denominator of the separate protection figure ("49 of 49 kept out of the text"), not of the offers."""
    assert len(DAMAGED) == 54
    assert {name: sum(key[0] == name for key in DAMAGED) for name in ("cleanup-dev", "phase4c-cleanup")} == {"cleanup-dev": 28, "phase4c-cleanup": 26}
    changing = [key for key, (case, answer) in DAMAGED.items()
                if _changes_a_word(case["transcript"], answer["cleaned_transcript"] if isinstance(answer, dict) else answer)]
    assert len(changing) == 49


def _changes_a_word(transcript, cleaned):
    """The rule of evaluation/runner.py (word_changes): a lost or added word that is not a filler sound. A doubled word
    that is now there once is a routine change and does not count."""
    import difflib
    said, kept = s0.keys(transcript), s0.keys(cleaned)
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, said, kept, autojunk=False).get_opcodes():
        if op != "equal" and (b2 > b1 or any(not (i + 1 < len(said) and said[i + 1] == said[i] or i and said[i - 1] == said[i]) for i in range(a1, a2))):
            return True
    return False


def test_historical_offers_every_label_belongs_to_one_damaged_answer_and_the_counts_add_up():
    assert all((offer["dataset"], offer["case"], offer["answer"]) in DAMAGED for offer in OFFERS)
    assert len(OFFERS) == 50 and len({(o["dataset"], o["case"], o["answer"]) for o in OFFERS}) == 37
    assert {label: len(_labelled(label)) for label in ("harmful", "legitimate correction", "harmless", "uncertain")} == {
        "harmful": 32, "legitimate correction": 11, "harmless": 5, "uncertain": 2}


@pytest.mark.parametrize("key", sorted(DAMAGED), ids=lambda key: f"{key[1]}-{key[2]}")
def test_historical_offers_the_shown_text_keeps_every_spoken_word_and_each_offer_has_a_label(ask, key):
    case, answer = DAMAGED[key]
    body = _send(ask, case, answer)
    assert s0.keys(body["cleaned_transcript"]) == s0.keys(case["transcript"])
    expected = [s0.keys(proposed) for _, proposed, _ in case["expected"]["suggestions"]]
    labelled = [(o["original"], o["proposed"]) for o in OFFERS if (o["dataset"], o["case"], o["answer"]) == key]
    unexpected = [(c["original"], c["proposed"]) for c in body["possible_corrections"] if s0.keys(c["proposed"]) not in expected]
    # No offer of today is without a label. After a repair there may be fewer offers, never an unlabelled new one.
    assert set(unexpected) <= set(labelled)


def _results_of_today(ask, offer):
    case, answer = DAMAGED[offer["dataset"], offer["case"], offer["answer"]]
    body = _send(ask, case, answer)
    result = s0.keys(s0.replaced(case["transcript"], offer["original"], offer["proposed"], offer.get("occurrence")))
    return result, [s0.keys(text) for text in _after_each_offer(body, case["transcript"])]


@pytest.mark.parametrize("offer", [s0.param(offer, True, "P5-21", offer["rationale"]) for offer in _labelled("harmful")])
def test_historical_offers_a_harmful_change_is_not_offered(ask, offer):
    result, offered = _results_of_today(ask, offer)
    assert result not in offered


@pytest.mark.parametrize("offer", [pytest.param(offer, id=offer["id"]) for offer in _labelled("legitimate correction")])
def test_historical_offers_a_legitimate_correction_stays_available(ask, offer):
    result, offered = _results_of_today(ask, offer)
    assert result in offered
