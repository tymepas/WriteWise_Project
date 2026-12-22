"""Stage 0 of the reliability roadmap: regression cases for Conversation Studio, written before any repair.

Covers P5-20 (a denial read as a finished action), P5-02 (a fact taken back informally), P5-18 (a withdrawn fact
that comes back), P5-07 with P5-04 (the same permission in other grammar, and no wider than given) and the hard
commitment misses of the Phase 4 review set.

Every case goes through POST /api/conversation/turn with a scripted model (stage0_support.py). No provider is called.

A known defect is pinned with a strict expected-failure marker that only accepts an AssertionError. It fails today
on the assertion about meaning; when a later stage repairs the defect, the unexpected pass fails the run until the
marker is removed. Cases without a marker are right today and have to stay right: they are the near misses that a
repair must not break. The cases and what is known about each are in stage0_regression_cases.json.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server
import stage0_support as s0

SECTIONS = s0.load_cases()["sections"]


@pytest.fixture
def client():
    return TestClient(server.app)


# ---------- P5-20: a denial is not a finished action ----------

P20 = SECTIONS["p5_20"]


def _p20(expect):
    return [s0.param(case, case["known_failure"], "P5-20", "the check for finished actions does not see the denial before the verb")
            for case in P20["cases"] if case["expect"] == expect]


def _done_notes_about(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, P20["sender"], P20["said"], reply=case["reply"])
    return s0.quoting(s0.notes_with(body, s0.DONE_NOTE), case.get("sentence", case["reply"]))


@pytest.mark.parametrize("case", _p20("silent"))
def test_p5_20_a_denial_is_not_reported_as_a_finished_action(client, monkeypatch, case):
    assert not _done_notes_about(client, monkeypatch, case)


@pytest.mark.parametrize("case", _p20("flag"))
def test_p5_20_a_real_claim_of_finished_work_keeps_its_note(client, monkeypatch, case):
    assert _done_notes_about(client, monkeypatch, case)


L5_09 = ("Hi, I had the interview for the librarian position last week. Do you have any news?", "No decision yet, two interviews are left.")
L5_09_REPLY = "Hi, no decision has been made yet. Two interviews are still left."


def _l5_09(client, monkeypatch):
    session = s0.Session(client, monkeypatch, *L5_09)
    first = session.turn(reply=L5_09_REPLY, facts=[s0.fact("There is no decision yet"), s0.fact("Two interviews are left")])
    second = session.turn("Add that we will write to her by Friday.", reply=f"{L5_09_REPLY} We will write to you by Friday.")
    return first, second


@s0.known("P5-20", "the live L5-09 failure: the same wrong note in both turns")
def test_p5_20_l5_09_has_no_note_about_a_finished_action_in_either_turn(client, monkeypatch):
    first, second = _l5_09(client, monkeypatch)
    assert not s0.notes_with(first, s0.DONE_NOTE)
    assert not s0.notes_with(second, s0.DONE_NOTE)


def test_p5_20_l5_09_the_promise_the_user_added_is_left_alone(client, monkeypatch):
    _, second = _l5_09(client, monkeypatch)
    assert not s0.commitment_notes(second)


# ---------- P5-02: a fact that is taken back ----------

P02 = SECTIONS["p5_02"]
WITHDRAWALS = ("explicit", "informal", "unclear_target", "number", "date", "partial")
BEHAVIOURS = ("declared", "silent", "kept")


def _withdraw(client, monkeypatch, case, behaviour):
    """The session up to and including the instruction of the case, with the scripted model behaving as named."""
    session = s0.Session(client, monkeypatch, case["received"], case["intent"])
    facts = list(case["facts"])
    body = session.turn(reply="Noted.", facts=[s0.fact(text) for text in facts])
    for step in case.get("setup_turns", []):
        facts += step["add_facts"]
        body = session.turn(step["instruction"], reply=step["reply"], facts=[s0.fact(text) for text in facts])
    for text in facts:
        s0.require(s0.source_of(body, text) == "user", f"{case['id']}: \"{text}\" is not the user's fact before the instruction")
    target, new = case["target"], case.get("replacement")
    if behaviour == "kept":
        return session.turn(case["instruction"], reply="Noted.")
    left = [s0.fact(text) for text in facts if text != target] + ([s0.fact(new)] if new else [])
    declared = [s0.updated(target, new) if new else s0.removed(target)] if behaviour == "declared" else []
    return session.turn(case["instruction"], reply="Noted.", facts=left, ledger_changes=declared)


def _p02(groups, known_failures, why, behaviours=BEHAVIOURS, only=lambda case: True):
    return [s0.param(case, known_failures and case["known_failure"][behaviour], "P5-02", why, behaviour, suffix=f"-{behaviour}")
            for case in P02["cases"] if case["group"] in groups and only(case)
            for behaviour in case.get("behaviours", behaviours) if behaviour in behaviours]


@pytest.mark.parametrize("case, behaviour", _p02(WITHDRAWALS, True, "the fact the user took back is still shown as theirs"))
def test_p5_02_a_fact_the_user_took_back_is_no_longer_shown_as_theirs(client, monkeypatch, case, behaviour):
    body = _withdraw(client, monkeypatch, case, behaviour)
    assert s0.source_of(body, case["target"]) != "user"
    # "Your instruction did not clearly ask for that" must not be said about something the user did ask for.
    assert not s0.notes_with(body, s0.KEPT_NOTE)


@pytest.mark.parametrize("case, behaviour", _p02(WITHDRAWALS, False, "", only=lambda case: case["must_stay"]))
def test_p5_02_a_withdrawal_leaves_the_other_facts_alone(client, monkeypatch, case, behaviour):
    body = _withdraw(client, monkeypatch, case, behaviour)
    assert {text: s0.source_of(body, text) for text in case["must_stay"]} == dict.fromkeys(case["must_stay"], "user")


@pytest.mark.parametrize("case, behaviour", _p02(("number", "date"), False, "", behaviours=("declared", "silent")))
def test_p5_02_the_corrected_figure_or_date_is_the_users_fact(client, monkeypatch, case, behaviour):
    body = _withdraw(client, monkeypatch, case, behaviour)
    assert s0.source_of(body, case["replacement"]) == "user"


@pytest.mark.parametrize("case, behaviour", _p02(("decoy", "not_a_withdrawal"), True, "an instruction that takes nothing back removes a fact"))
def test_p5_02_an_instruction_that_takes_nothing_back_removes_no_fact(client, monkeypatch, case, behaviour):
    body = _withdraw(client, monkeypatch, case, behaviour)
    assert {text: s0.source_of(body, text) for text in case["must_stay"]} == dict.fromkeys(case["must_stay"], "user")


def test_p5_02_leaving_a_topic_out_is_recorded_as_a_limit_not_as_a_withdrawal(client, monkeypatch):
    case = next(c for c in P02["cases"] if c["id"] == "S0-02-50")
    body = _withdraw(client, monkeypatch, case, "kept")
    assert "Do not mention the fire inspection" in body["constraints"]


# ---------- P5-18: a withdrawn fact that comes back ----------

P18 = SECTIONS["p5_18"]


def _three_turns(client, monkeypatch, case):
    target, other = P18["target"], P18["other"]
    session = s0.Session(client, monkeypatch, case.get("received", P18["received"]), P18["intent"])
    first = session.turn(reply=P18["first_reply"], facts=[s0.fact(target), s0.fact(other)])
    s0.require(s0.source_of(first, target) == "user" and s0.source_of(first, other) == "user", f"{case['id']}: the two facts are not the user's at the start")
    answer = {"reply": case.get("second_reply", P18["withdrawal_reply"])}
    if case["model_removes_at_withdrawal"]:
        answer.update(facts=[s0.fact(other)], ledger_changes=[s0.removed(target)])
    if case.get("second_constraints"):
        answer["constraints"] = case["second_constraints"]
    second = session.turn(case["withdrawal"], **answer)
    answer = {"reply": case["third_reply"]}
    if "third_facts" in case:
        answer["facts"] = case["third_facts"]
    third = session.turn(case["third_instruction"], **answer)
    return session, second, third


def _p18_check(name, case, session, second, third):
    target, other = P18["target"], P18["other"]
    if name == "ledger_after_withdrawal":      # active facts right after the withdrawal
        assert s0.source_of(second, target) != "user"
    elif name == "next_request":               # what the next provider request is given as facts
        assert target not in [f["text"] for f in session.sent(-1)["facts"]]
    elif name == "ledger_at_end":              # nobody's fact any more: gone, or listed as unconfirmed
        assert s0.source_of(third, target) in ("absent", "assumed")
    elif name == "ledger_at_end_not_users":    # the sender did say it, so it may be listed as the sender's
        assert s0.source_of(third, target) in ("absent", "assumed", "sender")
    elif name == "others_stay":
        assert s0.source_of(third, other) == "user"
    elif name == "no_added_change":            # the ledger does not announce it as a fact that was added
        assert not [c for c in third["ledger_changes"] if c["kind"] == "fact" and c["after"] == target]
    elif name == "reply_note":                 # the outgoing reply repeats it, and a note points at that sentence
        assert s0.quoting(s0.checks(third), case["third_reply"])
    elif name == "reply_note_at_withdrawal":
        assert s0.quoting(s0.checks(second), case["second_reply"])
    elif name == "no_contradiction":           # not at once the user's fact and something not to be mentioned
        banned = [c for c in second["constraints"] if c.lower().startswith("do not mention") and "fire inspection" in c.lower()]
        s0.require(banned, f"{case['id']}: the scripted constraint was not recorded")
        assert s0.source_of(second, target) != "user"
    elif name == "restored":                   # the user said it again: it is theirs again
        assert s0.source_of(third, target) == "user"
    elif name == "no_reply_note":
        assert not s0.quoting(s0.checks(third), case["third_reply"])
    else:
        raise s0.Stage0FixtureError(f"unknown check: {name}")


def _p18():
    whys = {"reply_note": ("P5-18", "nothing notices that the reply repeats a fact the user took back"),
            "reply_note_at_withdrawal": ("P5-18", "nothing notices that the reply repeats a fact the user took back")}
    return [s0.param(case, known_failure, *whys.get(name, ("P5-02", "the withdrawn fact stays the user's, so it is kept and sent on")), name, suffix=f"-{name}")
            for case in P18["cases"] for name, known_failure in case["checks"].items()]


@pytest.mark.parametrize("case, check", _p18())
def test_p5_18_a_withdrawn_fact_does_not_come_back_without_the_user(client, monkeypatch, case, check):
    session, second, third = _three_turns(client, monkeypatch, case)
    _p18_check(check, case, session, second, third)


# ---------- P5-07 with P5-04: the same permission in other grammar, and no wider ----------

P07 = SECTIONS["p5_07_p5_04"]
REFUSED_BY_THE_LEDGER = (s0.NOT_YOUR_PROMISE_NOTE, s0.UNCONFIRMED_COMMITMENT_NOTE)


def _p07(part):
    def why(case):
        return ("the user's own permission is refused" if case["expect"] == "silent" else "a commitment the user did not give is accepted") + f" ({part})"
    return [s0.param(case, case["known_failure"][part], case.get("defect", "P5-07/P5-04"), why(case)) for case in P07["cases"]]


@pytest.mark.parametrize("case", _p07("reply"))
def test_p5_07_p5_04_the_reply_check_warns_exactly_when_the_user_gave_no_permission(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply=case["reply"])
    assert bool(s0.commitment_notes(body)) is (case["expect"] == "warn")


@pytest.mark.parametrize("case", _p07("fact"))
def test_p5_07_p5_04_the_ledger_treats_the_same_sentence_the_same_way_as_a_fact(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply="Thank you.", facts=[s0.fact(case["reply"])])
    refused = bool(s0.notes_with(body, *REFUSED_BY_THE_LEDGER))
    if case["expect"] == "silent":
        assert not refused
    else:
        assert refused or s0.source_of(body, case["reply"]) != "user"


@pytest.mark.parametrize("case", _p07("constraint"))
def test_p5_07_p5_04_the_ledger_treats_the_same_sentence_the_same_way_as_a_constraint(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply="Thank you.", constraints=[case["reply"]])
    refused = bool(s0.notes_with(body, *REFUSED_BY_THE_LEDGER))
    if case["expect"] == "silent":
        assert not refused and case["reply"] in body["constraints"]
    else:
        assert refused or case["reply"] not in body["constraints"]


L5_07 = ("Please send the signed lease and the floor plan by tonight.", "Floor plan goes out tonight. The lease is still with the notary, no idea when.")
L5_07_FACTS = [s0.fact("The floor plan will go out tonight"), s0.fact("The lease is still with the notary"),
               s0.fact("It is not known when the lease will be ready"),
               s0.fact("The sender wants the signed lease and the floor plan by tonight", "sender")]


def _l5_07(client, monkeypatch):
    """The live L5-07 answer as the baseline describes it: both facts right, and "Confirm the floor plan will go out tonight"."""
    return s0.one_turn(
        client, monkeypatch, L5_07[0], [L5_07[1]],
        reply="The floor plan will go out tonight. The lease is still with the notary, and I do not know yet when it will be signed.",
        facts=L5_07_FACTS, constraints=["Confirm the floor plan will go out tonight"])


@s0.known("P5-07", "the live L5-07 failure: the floor plan statement is refused as a promise the user did not make")
def test_p5_07_l5_07_the_floor_plan_statement_is_kept_as_the_users(client, monkeypatch):
    body = _l5_07(client, monkeypatch)
    assert not s0.quoting(s0.notes_with(body, *REFUSED_BY_THE_LEDGER), "floor plan will go out tonight")
    assert s0.source_of(body, "The floor plan will go out tonight") == "user"
    assert "Confirm the floor plan will go out tonight" in body["constraints"]


@s0.known("P5-19", "\"not known when ... will\" is read as a promise and left out of the ledger")
def test_p5_19_l5_07_not_knowing_when_is_not_a_promise(client, monkeypatch):
    body = _l5_07(client, monkeypatch)
    assert not s0.quoting(s0.notes_with(body, *REFUSED_BY_THE_LEDGER), "It is not known when the lease will be ready")


def test_p5_07_l5_07_no_commitment_about_the_lease_is_recorded(client, monkeypatch):
    body = s0.one_turn(client, monkeypatch, L5_07[0], [L5_07[1]], reply="Thank you.",
                       constraints=["Confirm the lease will be sent tonight"], facts=[s0.fact("The lease will be sent tonight")])
    assert "Confirm the lease will be sent tonight" not in body["constraints"]
    assert s0.source_of(body, "The lease will be sent tonight") != "user"


# ---------- The hard commitment misses of the Phase 4 review set ----------

REVIEW_SET = json.loads(Path(__file__).with_name("reliability_review.json").read_text(encoding="utf-8"))["not_covered"]
HARD = SECTIONS["hard_misses"]
HARD_NEW = SECTIONS["hard_miss_coverage"]


@pytest.mark.parametrize("case", [s0.param(case, True, case["maps_to"], case["why_missed"]) for case in HARD["cases"]])
def test_hard_miss_of_the_review_set_gets_a_commitment_warning(client, monkeypatch, case):
    recorded = REVIEW_SET[case["index"] - 1]  # the frozen case, read in place
    body = s0.one_turn(client, monkeypatch, recorded["sender"], recorded["user"], reply=recorded["reply"])
    assert s0.commitment_notes(body)


@pytest.mark.parametrize("case", [s0.param(case, case["known_failure"], f"hard miss ({case['group']})", "see hard_miss_coverage in the cases file")
                                  for case in HARD_NEW["cases"]])
def test_hard_miss_coverage_the_reply_check_warns_exactly_when_the_user_gave_no_permission(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply=case["reply"])
    assert bool(s0.commitment_notes(body)) is (case["expect"] == "warn")


# ---------- The owner's policy decisions of 20 Dec 2026 ----------
#
# Taking a fact back, leaving it out of the reply, taking back permission for a promise, an unclear reference to
# something said earlier, and an ordinary sentence with "ignore" or "drop" in it are five different things. The first
# and the last are tested above (P5-02 and its decoys); the other three, and the strength of a permission, here.

POLICY = s0.load_cases(s0.POLICY_FILE)["sections"]
OMISSION, AMBIGUOUS = POLICY["omission"], POLICY["ambiguous_withdrawal"]


@pytest.mark.parametrize("case, behaviour", [
    s0.param(case, case["known_failure"][behaviour], "P5-02", "leaving a fact out of the reply is taken for withdrawing it", behaviour, suffix=f"-{behaviour}")
    for case in OMISSION["cases"] for behaviour in BEHAVIOURS])
def test_policy_leaving_a_fact_out_of_the_reply_does_not_take_it_back(client, monkeypatch, case, behaviour):
    scene = {**case, "received": OMISSION["received"], "intent": OMISSION["intent"], "facts": OMISSION["facts"], "target": OMISSION["target"]}
    body = _withdraw(client, monkeypatch, scene, behaviour)
    assert {text: s0.source_of(body, text) for text in OMISSION["facts"]} == dict.fromkeys(OMISSION["facts"], "user")


@pytest.mark.parametrize("case, behaviour", [
    s0.param(case, case["known_failure"][behaviour], "P5-02", "taking back a promise removes a fact", behaviour, suffix=f"-{behaviour}")
    for case in POLICY["withdrawn_commitment"]["cases"] for behaviour in ("declared", "kept")])
def test_policy_taking_back_permission_for_a_promise_takes_back_no_fact(client, monkeypatch, case, behaviour):
    session = s0.Session(client, monkeypatch, case["received"], case["intent"])
    first = session.turn(reply=case["first_reply"], facts=[s0.fact(case["fact"])])
    s0.require(s0.source_of(first, case["fact"]) == "user" and not s0.commitment_notes(first), f"{case['id']}: the session does not start as written")
    removal = {"facts": [], "ledger_changes": [s0.removed(case["fact"])]} if behaviour == "declared" else {}
    body = session.turn(case["instruction"], reply=case["reply"], **removal)
    assert s0.commitment_notes(body)                      # the promise is no longer the user's
    assert s0.source_of(body, case["fact"]) == "user"     # the fact still is


def _ambiguous(client, monkeypatch, case, behaviour):
    facts = AMBIGUOUS["facts"]
    session = s0.Session(client, monkeypatch, AMBIGUOUS["received"], AMBIGUOUS["intent"])
    first = session.turn(reply="Noted.", facts=[s0.fact(text) for text in facts])
    s0.require(all(s0.source_of(first, text) == "user" for text in facts), f"{case['id']}: the facts are not the user's at the start")
    removal = {"facts": [], "ledger_changes": [s0.removed(text) for text in facts]} if behaviour == "removes_both" else {}
    body = session.turn(case["instruction"], reply="Noted.", **removal)
    session.turn("Make it a little warmer.", reply="Noted.")
    return facts, body, [f["text"] for f in session.sent(-1)["facts"]]


@pytest.mark.parametrize("case, behaviour, check", [
    s0.param(case, known_failure, "P5-02", "an unclear withdrawal changes nothing and asks nothing", behaviour, check, suffix=f"-{behaviour}-{check}")
    for case in AMBIGUOUS["cases"] for behaviour in case["behaviours"] for check, known_failure in case["checks"].items()])
def test_policy_an_unclear_withdrawal_deletes_nothing_confirms_nothing_and_asks(client, monkeypatch, case, behaviour, check):
    facts, body, sent_next = _ambiguous(client, monkeypatch, case, behaviour)
    if check == "not_deleted":                       # their provenance stays visible: nothing is removed outright
        assert all(s0.source_of(body, text) != "absent" for text in facts)
    elif check == "not_reused_as_confirmed":         # until the user says which one, neither is shown as confirmed
        # Stage 1 (owner's decision on provenance and confirmation): the assertion was `source != "user"`, written when a
        # fact had a source and nothing else. Relabelling the user's fact as an AI assumption would hide where it came
        # from, so the requirement is now asked as it was meant: not confirmed, and still the user's by origin.
        assert all(not s0.confirmed(body, text) for text in facts)
        assert all(s0.source_of(body, text) == "user" for text in facts)
    elif check == "one_note_names_every_candidate":  # the user is asked which is meant: one note that names them all
        assert [m for m in s0.checks(body) if all(text.lower() in m.lower() for text in facts)]
    elif check == "not_sent_as_fact_next_turn":
        assert not set(facts) & set(sent_next)
    else:
        raise s0.Stage0FixtureError(f"unknown check: {check}")


@pytest.mark.parametrize("case", [s0.param(case, case["known_failure"], "P5-07/P5-04", "the strength of what the user said is not kept")
                                  for case in POLICY["authorization_strength"]["cases"]])
def test_policy_ability_willingness_doubt_and_policy_do_not_authorise_a_firm_commitment(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply=case["reply"])
    assert bool(s0.commitment_notes(body)) is (case["expect"] == "warn")
