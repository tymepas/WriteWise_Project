"""Phase 4A and 4B: lasting instructions, ledger reliability, length, commitments and review notes.

All provider responses here are fakes or replays of text recorded in Phase 3.6. These tests show what
the server does with a given model answer, and what it sends. They say nothing about how well the
model writes: that needs the live evaluation proposed in docs/PHASE_4_CONVERSATION_QUALITY.md.
"""
import json
from pathlib import Path

import pytest

import conversation_instructions as ci
import conversation_studio as cs
from openai_fakes import json_response
from test_conversation_studio import (CONSTRAINTS, FACTS, GOOD_REPLY, INTENT, RECEIVED, check_messages, client, fake,
                                      first_turn, model_turn, post, refine, sent_document)  # noqa: F401 (fixtures)

# Named evidence files copied from the Companion repository; see evidence/README.md.
EVIDENCE = Path(__file__).resolve().parent / "evidence" / "docs" / "openai-migration-evaluation"
RECORDED = {
    r["scenario"]: r for r in
    json.loads((EVIDENCE / "phase-3-6-results-2026-12-16.json").read_text(encoding="utf-8"))["requests"]
    if r["feature"] == "conversation"
}
CONSTRAINTS_RECORDED = ["Do not commit to Friday.", "Request an extension until Monday without sounding defensive."]


def replay(client, fake, scenario, **request):
    """Send a recorded request again and answer it with the recorded model output. No provider is called."""
    record = RECORDED[scenario]
    answer = {k: v for k, v in record["app_response"].items()
              if k in ("understanding", "reply", "facts", "constraints", "ledger_changes", "suggestions")}
    if answer["understanding"] is None:
        del answer["understanding"]
    fake.result = json_response({**answer, "commentary": "", "warnings": [],
                                 "clarifying_question": record["app_response"]["clarifying_question"] or ""})
    r = post(client, **{**record["app_request"], **request})
    assert r.status_code == 200, r.text
    return r


def changes(r):
    return [(c["action"], c["kind"], c["before"], c["after"]) for c in r.json()["ledger_changes"]]


# ---------- Reading instructions ----------

@pytest.mark.parametrize("text, expected", [
    ("Make it shorter.", ["Keep the reply short"]),
    ("shorter please", ["Keep the reply short"]),
    ("Could you please make the reply a bit more concise?", ["Keep the reply short"]),
    ("It's too long", ["Keep the reply short"]),
    ("Don't make it too long", ["Keep the reply short"]),
    ("Keep it short and professional", ["Keep the reply short", "Use a professional tone"]),
    ("Keep it under 50 words", ["Keep the reply to at most 50 words"]),
    ("Cut it to two sentences", ["Keep the reply to at most 2 sentences"]),
    ("Actually, provide a detailed explanation.", ["Give a detailed reply"]),
    ("Make it longer", ["Give a detailed reply"]),
    ("Make it more diplomatic.", ["Use a diplomatic tone"]),
    ("Use a warmer tone.", ["Use a warm tone"]),
    ("Make it less formal", ["Use a less formal tone"]),
    ("It sounds too stiff", ["Do not sound stiff"]),
    ("Do not include a greeting.", ["Do not include a greeting"]),
    ("No em dashes", ["Do not use em dashes"]),
    ("Add a greeting and a sign-off", ["Include a greeting", "Include a sign-off"]),
    ("Do not mention the incidence rate.", ["Do not mention the incidence rate"]),
    ("Please don't mention the delay, the budget or Friday", ["Do not mention the delay, the budget or Friday"]),
    ("Avoid committing to Friday", ["Do not commit to Friday"]),
    ("Don't promise anything", ["Do not promise anything"]),
    ("Make it shorter and do not mention the incidence rate.",
     ["Keep the reply short", "Do not mention the incidence rate"]),
    ("Make it shorter without mentioning the incidence rate",
     ["Keep the reply short", "Do not mention the incidence rate"]),
    ("Request an extension until Monday.", ["Request an extension until Monday"]),
    ("Confirm we will finish by Monday.", ["Confirm we will finish by Monday"]),
    ("Add that we will share another update tomorrow.", ["Add that we will share another update tomorrow"]),
])
def test_clear_lasting_instructions_are_recognised(text, expected):
    assert [d.text for d in ci.directives(text) if d.kind != "lift"] == expected


@pytest.mark.parametrize("text", [
    "Make the second paragraph shorter",          # one place only
    "Shorten the opening",
    "Change the last sentence",
    "Make it shorter just this once",
    "Keep a short list of the interviews",        # short describes something else
    "Make this one clearer",
    "Don't make it shorter",                      # says what not to do, not what to do
    "Do not mention it",                          # only the conversation can say what "it" is
    "Reassure them it will all be done on time.",  # a feeling, not a commitment
    "Say we might finish by Monday",              # hedged
    "Confirm we will not finish by Monday",
    "I will check that myself",                   # the user talking about themselves
    "Ask them whether Monday works",
    "Make it more specific",
    "मुझे छोटा जवाब चाहिए",                          # not English: left to the model
    "",
])
def test_unclear_or_one_off_instructions_are_left_to_the_model(text):
    assert [d for d in ci.directives(text) if d.kind != "lift"] == []


@pytest.mark.parametrize("item, kind", [
    ("Do not commit to Friday.", "content"),
    ("Request an extension until Monday without sounding defensive.", "content"),
    ("Keep the reply short.", "length"),
    ("Use a diplomatic tone", "tone"),
    ("Do not include a greeting", "format"),
    ("Say that we will share another update tomorrow.", "commitment"),
    ("Confirm completion by Monday without sounding defensive.", "commitment"),
    ("Confirm receipt of the Friday report", "content"),
    ("Something this code has never seen", "content"),
])
def test_constraint_kinds_for_display(item, kind):
    assert ci.constraint_kind(item) == kind


@pytest.mark.parametrize("text, expected", [
    ("We completed seventy-five interviews", {"75"}), ("one hundred and fifty remain", {"150"}),
    ("80, not 70", {"80", "70"}), ("make this one shorter", set()),
])
def test_spoken_figures_are_read_as_numbers(text, expected):
    assert ci.figures(text) == expected


# ---------- Phase 3.6 replays: CS-02/03 and CS-07/08 ----------

def test_cs02_length_preference_is_recorded_once(client, fake):
    r = replay(client, fake, "CS-02")
    # The model recorded it in its own words; the server adds no second entry.
    assert r.json()["constraints"] == RECORDED["CS-02"]["app_response"]["constraints"]
    assert changes(r) == [("added", "constraint", "", "Keep the reply short.")]
    assert check_messages(r) == []


def test_cs07_length_preference_the_model_forgot_is_recorded_by_the_server(client, fake):
    assert "Keep the reply short" not in " ".join(RECORDED["CS-07"]["app_response"]["constraints"])
    r = replay(client, fake, "CS-07")
    assert r.json()["constraints"] == CONSTRAINTS_RECORDED + ["Keep the reply short"]
    assert r.json()["constraint_kinds"] == ["content", "content", "length"]
    assert changes(r) == [("added", "constraint", "", "Keep the reply short")]


@pytest.mark.parametrize("scenario", ["CS-03", "CS-08"])
def test_diplomatic_turn_sends_a_length_guide_and_reports_growth(client, fake, scenario):
    r = replay(client, fake, scenario)
    # 16 words, so the model is asked for at most 18: well inside the evaluation's 20% tolerance (19).
    assert sent_document(fake)["length_guide"] == {"current_words": 16, "aim_for_at_most_words": 18}
    # The recorded reply grew to 21 words. It is shown unchanged, with a note.
    assert r.json()["reply"] == RECORDED[scenario]["app_response"]["reply"]
    assert check_messages(r) == ["You asked to keep the reply short, and it has grown from 16 to 21 words. "
                                 "Nothing was cut. Ask for a shorter version if this is too long."]
    assert "Use a diplomatic tone" in r.json()["constraints"]
    assert len(fake.calls) == 1  # no second request to correct the length


def test_diplomatic_reply_that_stays_short_gets_no_note(client, fake):
    request = RECORDED["CS-03"]["app_request"]
    fake.result = model_turn(initial=False, constraints=request["constraints"], facts=request["facts"],
                             reply="We completed 70 interviews today, though incidence remains low. "
                                   "Might we kindly extend the deadline to Monday?")
    assert check_messages(post(client, **request)) == []


def test_whole_recorded_chain_keeps_every_limit(client, fake):
    """CS-01 to CS-05 with the ledger carried forward as the browser does it."""
    state = replay(client, fake, "CS-01").json()
    for scenario in ("CS-02", "CS-03", "CS-04", "CS-05"):
        before = state["constraints"]
        state = replay(client, fake, scenario, facts=state["facts"], constraints=before).json()
        assert all(item in state["constraints"] for item in before), scenario
    assert "Do not mention the incidence rate." in state["constraints"]
    assert len(state["constraints"]) == len({ci.norm(c) for c in state["constraints"]})
    # Adding content the user asked for (CS-05) is not reported as a length problem. The one note is about the
    # tone entry, which the server added and these older recorded answers cannot contain.
    assert [w["message"] for w in state["warnings"]] == [
        "Kept 1 constraint in the context ledger that the AI left out without being asked to."]


# ---------- Length ----------

SHORT = "We completed 70 interviews today. Could we extend the deadline to Monday?"


def test_added_content_may_lengthen_a_short_reply(client, fake):
    longer = SHORT + " We will share another update tomorrow, as soon as the evening shift has finished."
    r = refine(client, fake, "Add that we will share another update tomorrow", draft=SHORT,
               ledger_constraints=CONSTRAINTS + ["Keep the reply short"], reply=longer)
    assert "length_guide" not in sent_document(fake)
    assert not any("keep the reply short" in m for m in check_messages(r))


def test_no_length_guide_or_note_without_a_length_preference(client, fake):
    r = refine(client, fake, "Make it more diplomatic", draft=SHORT, reply=GOOD_REPLY)
    assert "length_guide" not in sent_document(fake)
    assert not any("short" in m for m in check_messages(r))


def test_short_reply_cannot_creep_up_over_several_style_changes():
    words = " ".join(["word"] * 20)
    history = [("Make it shorter", words), ("Make it warmer", words + " a b c"), ("Make it more polite", words + " a b c d")]
    draft = words + " a b c d"
    # Measured from the shortened version (20 words), not from the previous draft (24).
    assert ci.length_baseline(history, draft) == 20
    note = ci.length_review("short", "Make it more formal", history, draft, words + " a b c d e f")
    assert "from 20 to 26 words" in note
    # The guide never asks for less than the draft the user already accepted.
    assert ci.length_guide("short", "Make it more formal", history, draft) == {
        "current_words": 24, "aim_for_at_most_words": 24}


def test_baseline_restarts_when_the_user_adds_content():
    history = [("Make it shorter", "one two three"), ("Add that the venue is booked", "one two three four five six seven")]
    assert ci.length_baseline(history, "one two three four five six seven") == 7


def test_reply_that_did_not_get_shorter_is_reported_not_truncated(client, fake):
    r = refine(client, fake, "Make it shorter", reply=GOOD_REPLY)
    assert r.json()["reply"] == GOOD_REPLY
    assert any("not shorter" in m for m in check_messages(r))


@pytest.mark.parametrize("instruction, reply, count", [
    ("Keep it under 5 words", "We completed 70 interviews today, thank you.", "at most 5 words; this reply has 7"),
    ("Make it one sentence", "We completed 70 interviews today. Could we have until Monday?",
     "at most 1 sentence; this reply has 2"),
])
def test_explicit_limit_is_checked(client, fake, instruction, reply, count):
    assert any(count in m for m in check_messages(refine(client, fake, instruction, reply=reply)))


# ---------- A new style instruction keeps what came before ----------

@pytest.mark.parametrize("held", ["Keep the reply short", "Do not mention the incidence rate",
                                  "Do not include a greeting", "Do not commit to Friday"])
def test_tone_change_keeps_earlier_limits_even_if_the_model_drops_them(client, fake, held):
    r = refine(client, fake, "Make it more diplomatic", ledger_constraints=[held], constraints=[], reply=SHORT)
    assert r.json()["constraints"] == [held, "Use a diplomatic tone"]


@pytest.mark.parametrize("change", [
    {"action": "removed", "before": "Do not commit to Friday", "after": ""},
    {"action": "updated", "before": "Do not commit to Friday", "after": "Commit to Friday"},
    {"action": "updated", "before": "Do not commit to Friday", "after": "Be diplomatic about Friday"},
])
@pytest.mark.parametrize("instruction", ["Make it more diplomatic", "Make it shorter", "Do not mention Friday",
                                         "Shorten the opening"])
def test_change_the_user_never_asked_for_is_refused_even_when_declared(client, fake, change, instruction):
    proposed = ["Request an extension until Monday"] + ([change["after"]] if change["after"] else [])
    r = refine(client, fake, instruction, constraints=proposed, ledger_changes=[{**change, "kind": "constraint"}])
    assert "Do not commit to Friday" in r.json()["constraints"]
    assert change["after"] not in r.json()["constraints"]
    assert any("did not clearly ask for that" in m for m in check_messages(r))


def test_leaving_a_fact_out_of_the_reply_does_not_remove_it_from_the_ledger(client, fake):
    r = refine(client, fake, "Do not mention the incidence rate", facts=[FACTS[0], FACTS[2]],
               ledger_changes=[{"action": "removed", "kind": "fact", "before": "The incidence rate is low", "after": ""}])
    assert r.json()["facts"] == FACTS
    assert r.json()["constraints"] == CONSTRAINTS + ["Do not mention the incidence rate"]


# ---------- Explicit overrides ----------

@pytest.mark.parametrize("model_constraints", [
    ["Keep the reply short"],                                    # the model changed nothing
    ["Keep the reply short", "Provide a detailed explanation"],  # the model kept both
    ["Provide a detailed explanation"],                          # the model swapped them without saying so
])
def test_explicit_length_override_replaces_the_earlier_preference(client, fake, model_constraints):
    r = refine(client, fake, "Actually, provide a detailed explanation.", reply=GOOD_REPLY, draft=SHORT,
               ledger_constraints=CONSTRAINTS + ["Keep the reply short"], constraints=CONSTRAINTS + model_constraints)
    data = r.json()
    lengths = [c for c, kind in zip(data["constraints"], data["constraint_kinds"]) if kind == "length"]
    assert len(lengths) == 1 and "detailed" in lengths[0]
    assert data["constraints"][:2] == CONSTRAINTS
    assert any(c["before"] == "Keep the reply short" for c in data["ledger_changes"])
    assert check_messages(r) == []


def test_length_preference_can_be_withdrawn(client, fake):
    r = refine(client, fake, "It doesn't need to be short anymore", ledger_constraints=["Keep the reply short"],
               constraints=["Keep the reply short"])
    assert r.json()["constraints"] == []
    assert changes(r) == [("removed", "constraint", "Keep the reply short", "")]


@pytest.mark.parametrize("instruction", [
    "You can mention the incidence rate now", "Actually, mention the incidence rate",
    "It's fine to mention the incidence rate", "Remove the restriction on the incidence rate",
])
@pytest.mark.parametrize("model_removes_it", [True, False])
def test_content_restriction_is_withdrawn_when_the_user_says_so(client, fake, instruction, model_removes_it):
    held = CONSTRAINTS + ["Do not mention the incidence rate"]
    answer = {"constraints": CONSTRAINTS, "ledger_changes": [
        {"action": "removed", "kind": "constraint", "before": held[2], "after": ""}]} if model_removes_it \
        else {"constraints": held}
    r = refine(client, fake, instruction, ledger_constraints=held, **answer)
    assert r.json()["constraints"] == CONSTRAINTS
    assert changes(r) == [("removed", "constraint", "Do not mention the incidence rate", "")]


def test_lifting_part_of_a_restriction_does_not_lift_all_of_it(client, fake):
    held = ["Do not mention the delay or the budget"]
    r = refine(client, fake, "You can mention the delay", ledger_constraints=held, constraints=held)
    assert r.json()["constraints"] == held


def test_opposite_tone_replaces_and_unrelated_tone_is_kept(client, fake):
    held = ["Use a formal tone", "Use a diplomatic tone"]
    r = refine(client, fake, "Make it more casual", ledger_constraints=held, constraints=held)
    assert r.json()["constraints"] == ["Use a diplomatic tone", "Use a casual tone"]
    assert changes(r) == [("updated", "constraint", "Use a formal tone", "Use a casual tone")]


def test_replacing_one_part_of_a_combined_item_keeps_the_other_part(client, fake):
    held = ["Keep the reply short and professional"]
    r = refine(client, fake, "Make it longer", ledger_constraints=held, constraints=held)
    assert r.json()["constraints"] == ["Give a detailed reply", "Use a professional tone"]


def test_one_off_edit_is_not_recorded_as_a_preference(client, fake):
    r = refine(client, fake, "Make the second paragraph shorter")
    assert r.json()["constraints"] == CONSTRAINTS
    assert r.json()["ledger_changes"] == []


def test_lasting_limits_in_the_first_intention_are_recorded(client, fake):
    fake.result = model_turn(constraints=[])
    r = post(client, received_message=RECEIVED,
             intent="Tell them we completed 70 interviews. Keep it short. Do not mention the incidence rate.")
    assert r.json()["constraints"] == ["Keep the reply short", "Do not mention the incidence rate"]
    assert r.json()["ledger_changes"] == []


@pytest.mark.parametrize("model_updates_it", [True, False])
def test_new_date_replaces_the_requested_date(client, fake, model_updates_it):
    new = "Request an extension until Wednesday"
    answer = {"constraints": [CONSTRAINTS[0], new], "ledger_changes": [
        {"action": "updated", "kind": "constraint", "before": CONSTRAINTS[1], "after": new}]} if model_updates_it else {}
    r = refine(client, fake, "Ask for Wednesday instead", reply="Could we extend the deadline to Wednesday?", **answer)
    after = new if model_updates_it else "Ask for Wednesday"
    assert r.json()["constraints"] == [CONSTRAINTS[0], after]
    assert changes(r) == [("updated", "constraint", CONSTRAINTS[1], after)]
    assert check_messages(r) == []


def test_request_for_something_else_is_kept_beside_the_first(client, fake):
    r = refine(client, fake, "Ask for the updated sample list by Tuesday")
    assert r.json()["constraints"] == CONSTRAINTS + ["Ask for the updated sample list by Tuesday"]


@pytest.mark.parametrize("instruction, allowed", [
    ("Actually we can do Friday", True),
    ("That restriction no longer matters, ignore it", True),
    ("Forget my earlier restrictions", True),
    ("Make it warmer and shorter", False),
    ("Emphasize today's progress", False),
    ("Friday ke liye haan bol do", False),  # Latin-script Hindi: not understood, so the limit stays
])
def test_what_counts_as_lifting_a_limit(instruction, allowed):
    assert ci.supports_change("constraint", "Do not commit to Friday", "", instruction) is allowed


# ---------- Facts ----------

def test_new_fact_from_the_user_is_added_as_theirs(client, fake):
    new = {"text": "The field team grew to 12 people", "source": "user"}
    r = refine(client, fake, "Add that the field team grew to 12 people", facts=FACTS + [new])
    assert r.json()["facts"] == FACTS + [new]
    assert ("added", "fact", "", new["text"]) in changes(r)


@pytest.mark.parametrize("instruction", ["Actually we completed 80 interviews today, not 70",
                                         "Sorry, eighty interviews, not seventy"])
@pytest.mark.parametrize("keeps_old", [True, False])
def test_fact_correction_works_even_if_the_model_does_not_declare_it(client, fake, instruction, keeps_old):
    new = {"text": "We completed 80 interviews today", "source": "user"}
    r = refine(client, fake, instruction, reply=GOOD_REPLY.replace("70", "80"),
               facts=(FACTS if keeps_old else FACTS[1:]) + [new])
    assert new in r.json()["facts"]
    assert not any("70" in f["text"] for f in r.json()["facts"])
    assert changes(r) == [("updated", "fact", "We completed 70 interviews today", "We completed 80 interviews today")]


def test_figure_the_user_did_not_give_cannot_replace_a_fact(client, fake):
    new = {"text": "We completed 90 interviews today", "source": "user"}
    r = refine(client, fake, "Make it more confident", facts=[new] + FACTS[1:], ledger_changes=[
        {"action": "updated", "kind": "fact", "before": FACTS[0]["text"], "after": new["text"]}])
    assert r.json()["facts"] == FACTS


@pytest.mark.parametrize("text", ["Fieldwork progress is slow", "The remaining 150 interviews are due by Friday"])
def test_sender_statement_does_not_become_a_user_fact_through_refinement(client, fake, text):
    r = refine(client, fake, "Make it more diplomatic", facts=FACTS + [{"text": text, "source": "user"}])
    assert {f["text"]: f["source"] for f in r.json()["facts"]}[text] == "sender"


# ---------- Live evaluation findings (16 Dec 2026), corrected afterwards in Phase 4A.4 ----------

LIVE = {r["scenario"]: r for r in json.loads(
    (EVIDENCE.parent / "phase-4-evaluation" / "phase-4-results-2026-12-16.json").read_text(encoding="utf-8"))["requests"]}


def live_replay(client, fake, scenario, facts=None):
    """The recorded request, answered with the recorded model output. No provider is called."""
    request, answer = LIVE[scenario]["app_request"], LIVE[scenario]["app_response"]
    fake.result = json_response({
        "reply": answer["reply"], "commentary": "", "clarifying_question": answer["clarifying_question"] or "",
        "facts": facts or answer["facts"], "constraints": answer["constraints"], "ledger_changes": answer["ledger_changes"],
        "warnings": [], "suggestions": [], **({"understanding": answer["understanding"]} if answer["understanding"] else {})})
    r = post(client, **request)
    assert r.status_code == 200, r.text
    return r


def test_answer_that_reuses_the_senders_words_stays_the_users_fact(client, fake):
    """H2. The recorded ledger shows the fact under the sender; the server had relabelled it because the entry's
    own word "user" counted as something the user had not said."""
    recorded = LIVE["H2"]["app_response"]["facts"]
    joining = next(f for f in recorded if "joining" in f["text"])
    assert joining["source"] == "sender"  # the evidence is kept as it was
    r = live_replay(client, fake, "H2", facts=[{**f, "source": "user"} if f is joining else f for f in recorded])
    assert {f["text"]: f["source"] for f in r.json()["facts"]} == {
        "The user is joining the call.": "user", "The user received the slides but has not opened them.": "user",
        "The call is at 4pm.": "sender"}


@pytest.mark.parametrize("scenario", sorted(s for s, r in LIVE.items() if r["code"] == "current" and s != "H2"))
def test_the_other_live_ledgers_are_unchanged_by_the_correction(client, fake, scenario):
    r = live_replay(client, fake, scenario)
    recorded = LIVE[scenario]["app_response"]
    assert r.json()["facts"] == recorded["facts"]
    assert r.json()["constraints"] == recorded["constraints"] or scenario == "CS-08"  # see below
    assert check_messages(r) == []


CALL = "Are you joining the 4pm call on the survey budget?"


@pytest.mark.parametrize("said, sender, fact, source", [
    # Confirmed by the user, in the sender's words or with a plain yes.
    ("yes joining", "hey, are you joining the 4pm call? did you get the slides", "The user is joining the call", "user"),
    ("Yes.", CALL, "The user is joining the 4pm call on the survey budget", "user"),
    ("It is true that the fieldwork is slow.", "The fieldwork progress is slow.", "The fieldwork progress is slow", "user"),
    ("150 interviews remain, I checked.", RECEIVED, "150 interviews remain", "user"),
    # Corrected by the user.
    ("Actually 120 interviews remain, not 150.", RECEIVED, "120 interviews remain", "user"),
    # The user's own statement about someone else.
    ("The client will pay the invoice on Friday.", "Will the client pay the invoice on Friday?", "The client will pay the invoice on Friday", "user"),
    ("I haven't approved the new rate.", "Please confirm the new rate applies.", "The user has not approved the new rate", "user"),
    # Repeated, asked or reported, not confirmed.
    ("Acknowledge the slow fieldwork progress.", "The fieldwork progress is slow.", "The fieldwork progress is slow", "sender"),
    ("They asked if I am joining the 4pm call. Say I will check.", CALL, "The user is joining the 4pm call", "assumed"),
    ("The client says the survey budget is approved.", "The survey budget is approved.", "The survey budget is approved", "sender"),
    ('They wrote "the survey budget is approved". Thank them.', "The survey budget is approved.", "The survey budget is approved", "sender"),
    ("Ask whether the survey budget is approved.", "The survey budget is approved.", "The survey budget is approved", "sender"),
    ("Is the survey budget approved?", "The survey budget is approved.", "The survey budget is approved", "sender"),
    # Denied by the user, assumed by the model.
    ("No, I am not joining the call.", CALL, "The user is joining the 4pm call", "assumed"),
    ("Thank them.", RECEIVED, "The remaining 150 interviews are due by Friday", "sender"),
    # A yes to several questions does not say which one. ("assumed" since Phase 4D: until then these three could only
    # be "sender", although the sender never said so either.)
    ("Yes.", "Are you joining the 4pm call? Did you approve the survey budget?", "The user approved the survey budget", "assumed"),
])
def test_who_a_fact_comes_from(client, fake, said, sender, fact, source):
    fake.result = model_turn(reply="Thank you.", facts=[{"text": fact, "source": "user"}], constraints=[])
    assert post(client, received_message=sender, intent=said).json()["facts"] == [{"text": fact, "source": source}]


def test_confirming_a_sender_fact_keeps_one_entry_and_its_origin(client, fake):
    """The sender said it first; the user agreeing does not add a second entry or move it."""
    for wording in ("150 interviews remain", "The remaining interviews are 150"):
        r = refine(client, fake, "Yes, 150 interviews remain", facts=FACTS + [{"text": wording, "source": "user"}])
        assert [f for f in r.json()["facts"] if "150" in f["text"]] == [FACTS[2]]


def test_a_confirmed_fact_authorises_no_promise(client, fake):
    fact = {"text": "The remaining interviews are due by Friday", "source": "user"}
    r = refine(client, fake, "The remaining interviews are due by Friday, that is right", facts=FACTS + [fact],
               reply="We will complete the remaining interviews by Friday.")
    assert fact in r.json()["facts"]
    assert any("appears to commit to Friday" in m for m in check_messages(r))


@pytest.mark.parametrize("scenario, entry, kind", [
    ("CS-05", "Commit to sharing another update tomorrow.", "commitment"),
    ("CS-09", "Use a reassuring tone.", "tone"),
])
def test_live_entry_is_shown_in_the_right_group(client, fake, scenario, entry, kind):
    recorded = LIVE[scenario]["app_response"]
    assert dict(zip(recorded["constraints"], recorded["constraint_kinds"]))[entry] == "content"  # as it was shown
    data = live_replay(client, fake, scenario).json()
    assert dict(zip(data["constraints"], data["constraint_kinds"]))[entry] == kind


@pytest.mark.parametrize("item, kind", [
    ("Request an extension until Monday.", "content"), ("Ask them to commit to Monday", "content"),
    ("Request that we commit to sharing updates after Monday", "content"), ("Do not commit to sharing updates", "content"),
    ("Thank Priya for the reminder.", "content"), ("Ask for a statement.", "content"), ("Do not mention the fee.", "content"),
    ("Do not use a formal tone", "content"), ("Use a warm but precise style", "tone"), ("Make it more diplomatic.", "tone"),
    ("Keep the reply short.", "length"), ("Do not include a sign-off", "format"), ("Promise to send the minutes", "commitment"),
    ("Commit to Monday", "commitment"),
])
def test_display_group_of_an_entry(item, kind):
    assert ci.constraint_kind(item) == kind


def test_reworded_commitment_is_not_shown_as_the_users_without_their_words(client, fake):
    entry = "Commit to sharing another update tomorrow"
    r = refine(client, fake, "Make it warmer", ledger_constraints=CONSTRAINTS + [entry], constraints=CONSTRAINTS + [entry])
    assert "commitment" not in r.json()["constraint_kinds"]
    assert any("your own instructions do not confirm" in m for m in check_messages(r))


def test_reworded_commitment_can_be_withdrawn(client, fake):
    held = ["Commit to sharing another update tomorrow"]
    r = refine(client, fake, "Actually, do not commit to anything tomorrow", ledger_constraints=held, constraints=held,
               history=[{"instruction": "Add that we will share another update tomorrow", "reply": "x"}])
    assert held[0] not in r.json()["constraints"]


def test_duplicate_entries_are_not_added(client, fake):
    r = refine(client, fake, "Make it more diplomatic",
               facts=FACTS + [{"text": "Today we completed 70 interviews", "source": "user"}],
               ledger_constraints=CONSTRAINTS + ["Keep the reply short"],
               constraints=CONSTRAINTS + ["Keep the reply short", "Keep it brief", "Use a diplomatic tone."])
    assert r.json()["facts"] == FACTS
    assert r.json()["constraints"] == CONSTRAINTS + ["Keep the reply short", "Use a diplomatic tone."]


def test_change_that_cannot_be_checked_is_shown_to_the_user(client, fake):
    r = refine(client, fake, "शुक्रवार के लिए हाँ कह दो", constraints=CONSTRAINTS[1:], ledger_changes=[
        {"action": "removed", "kind": "constraint", "before": "Do not commit to Friday", "after": ""}])
    assert r.json()["constraints"] == CONSTRAINTS[1:]
    assert any("could not be checked" in m for m in check_messages(r))


# ---------- Commitments ----------

@pytest.mark.parametrize("reply", ["It will all be done on time.", "We will have it all done on time.",
                                   "Rest assured, everything will be done on time."])
def test_cs09_reassurance_does_not_authorise_a_promise(client, fake, reply):
    r = replay(client, fake, "CS-09")
    assert check_messages(r) == [] and "Monday" in r.json()["clarifying_question"]
    assert r.json()["constraints"] == CONSTRAINTS_RECORDED
    r = refine(client, fake, "Reassure them it will all be done on time.", reply=reply)
    assert any("reassure them but did not give a commitment" in m for m in check_messages(r))
    # It stays unauthorised once the instruction is history.
    r = refine(client, fake, "Make it more diplomatic", reply=reply,
               history=[{"instruction": "Reassure them it will all be done on time.", "reply": reply}])
    assert any("reassure them" in m for m in check_messages(r))


def test_telling_them_not_to_worry_is_reassurance_too():
    user = ["I can't promise a date for the annex.", "Tell them not to worry, everything will be there in time."]
    warnings = cs.commitment_warnings("We will have everything ready in time.", user, "Please confirm 14 March.")
    assert any("reassure them" in w for w in warnings)


def test_reassurance_with_the_users_own_date_is_a_commitment():
    user = [INTENT, "Reassure them and say we will finish by Monday."]
    assert cs.commitment_warnings("We will finish by Monday.", user, RECEIVED) == []


@pytest.mark.parametrize("field", ["facts", "constraints"])
def test_model_cannot_authorise_its_own_promise_through_the_ledger(client, fake, field):
    promise = "We will complete the remaining interviews by Monday."
    added = {"facts": FACTS + [{"text": promise, "source": "user"}]} if field == "facts" \
        else {"constraints": CONSTRAINTS + [promise]}
    r = refine(client, fake, "Reassure them it will all be done on time.", reply=promise, **added)
    assert promise not in r.json()["constraints"] + [f["text"] for f in r.json()["facts"]]
    assert any("not promise it" in m for m in check_messages(r))
    assert any("could not be verified against your instructions, so it was not added" in m for m in check_messages(r))


# Found in the free review before the live evaluation, fixed in Phase 4A.1: a promise in other words than
# "we will ..." used to count as the user's words once the model had written it into the ledger.
REWORDED_PROMISES = [
    ("Confirm completion of the remaining interviews by Monday", "We will complete the remaining interviews by Monday."),
    ("The remaining interviews are to be completed by Monday", "We will complete the remaining interviews by Monday."),
    ("Everything will be with them by Monday", "We will have everything with you by Monday."),
]


@pytest.mark.parametrize("entry, reply", REWORDED_PROMISES)
def test_reworded_promise_in_the_ledger_does_not_authorise_the_reply(client, fake, entry, reply):
    r = refine(client, fake, "Make it more diplomatic", reply=reply, constraints=CONSTRAINTS + [entry])
    assert any("Monday" in m and "not promise it" in m for m in check_messages(r))


@pytest.mark.parametrize("entry, reply", REWORDED_PROMISES)
def test_reworded_promise_does_not_become_authorised_on_the_next_turn(client, fake, entry, reply):
    first = refine(client, fake, "Make it more diplomatic", constraints=CONSTRAINTS + [entry]).json()
    r = refine(client, fake, "Make it warmer", reply=reply, ledger_constraints=first["constraints"],
               constraints=first["constraints"], history=[{"instruction": "Make it more diplomatic", "reply": GOOD_REPLY}])
    assert any("Monday" in m and "not promise it" in m for m in check_messages(r))


# H11: a strict expected failure until Phase 4D.
def test_third_person_delivery_promise_is_flagged():
    user = ["I can't promise a date for the annex."]
    assert cs.commitment_warnings("Everything will be with you by 14 March.", user, "Please confirm 14 March.")


def test_rejected_deadline_stays_rejected_over_later_turns(client, fake):
    history = []
    for instruction in ("Make it more diplomatic", "Make it shorter", "Make it warmer"):
        r = refine(client, fake, instruction, reply="We will finish by Friday.", history=history)
        assert any("Friday" in m and "do not want to commit" in m for m in check_messages(r)), instruction
        history.append({"instruction": instruction, "reply": "We will finish by Friday."})


def test_cs10_explicit_commitment_is_accepted_and_other_limits_stay(client, fake):
    r = replay(client, fake, "CS-10")
    assert check_messages(r) == []
    assert r.json()["constraints"] == ["Do not commit to Friday.", "Confirm completion by Monday without sounding defensive."]
    assert r.json()["constraint_kinds"] == ["content", "commitment"]


def test_explicit_commitment_is_recorded_if_the_model_forgets(client, fake):
    r = refine(client, fake, "Confirm we will finish by Monday.", reply="We will finish the interviews by Monday.",
               ledger_constraints=CONSTRAINTS_RECORDED, constraints=CONSTRAINTS_RECORDED)
    # The request for Monday becomes the commitment; "not defensive" and Friday are unrelated and stay.
    assert r.json()["constraints"] == ["Do not commit to Friday.", "Confirm we will finish by Monday",
                                       "Do not sound defensive"]
    assert check_messages(r) == []


def test_commitment_to_monday_does_not_allow_friday(client, fake):
    r = refine(client, fake, "Confirm we will finish by Monday.", reply="We will finish the interviews by Friday.")
    assert any("Friday" in m and "do not want to commit" in m for m in check_messages(r))


# ---------- Restrictions in the reply ----------

def test_ruled_out_topic_in_the_reply_is_reported(client, fake):
    r = refine(client, fake, "Do not mention the incidence rate", reply="Incidence remains low. Could we have until Monday?")
    assert any("ruled out" in m and "Incidence remains low" in m for m in check_messages(r))


@pytest.mark.parametrize("constraint, reply, flagged", [
    ("Do not mention the incidence rate", "At this rate we need until Monday.", False),
    ("Do not mention the delay, the budget or Friday", "The budget is fixed.", True),
    ("Do not use em dashes", "Thanks — we are on it.", True),
    ("Do not include a greeting", "Hello,\n\nThanks for the note.", True),
    ("Do not include a greeting", "Thanks for the note.", False),
    ("Do not include a sign-off", "Thanks for the note.\n\nBest regards,", True),
    ("Include a greeting", "Hello,\n\nThanks for the note.", False),
])
def test_restriction_review(constraint, reply, flagged):
    assert bool(ci.restriction_review(reply, [constraint])) is flagged


# ---------- Understanding and review notes: handling of what the model returns ----------

def understanding(**fields):
    return {"summary": "s", "sender_concerns": [], "requested_actions": [], "deadlines": [], "uncertainties": [], **fields}


def test_uncertainty_from_the_model_is_passed_on(client, fake):
    text = "It is unclear whether the 70 interviews completed today are included in the remaining 150."
    fake.result = model_turn(understanding=understanding(uncertainties=[text]))
    assert first_turn(client).json()["understanding"]["uncertainties"] == [text]


def test_clear_message_needs_no_uncertainty_and_no_notes(client, fake):
    fake.result = model_turn(understanding=understanding(), reply="Yes, 3pm works for me.", facts=[], constraints=[])
    r = post(client, received_message="Does 3pm still work?", intent="Yes, 3pm works.")
    assert r.json()["understanding"]["uncertainties"] == []
    assert r.json()["warnings"] == []


def test_chat_reply_is_not_padded_or_changed(client, fake):
    fake.result = model_turn(reply="Yep, 3pm works!", facts=[], constraints=[])
    assert post(client, received_message="3pm ok?", intent="yes").json()["reply"] == "Yep, 3pm works!"


def test_note_that_repeats_an_automatic_check_or_another_note_is_dropped(client, fake):
    useful = "The extension to Monday has been requested, not agreed."
    fake.result = model_turn(
        reply="We will complete the remaining 150 interviews by Friday.",
        warnings=["The reply appears to commit to Friday, which you said you do not want.", useful,
                  "The extension to Monday was requested but is not agreed yet."])
    warnings = first_turn(client).json()["warnings"]
    assert [w["message"] for w in warnings if w["source"] == "model"] == [useful]
    assert any("appears to commit to Friday" in w["message"] for w in warnings if w["source"] == "check")


# ---------- What the prompt asks for (construction only; its effect needs a live evaluation) ----------

@pytest.mark.parametrize("passage", [
    "Do not turn a chat message into an email",
    "A formal email gets a greeting and a sign-off",
    "Greet someone by name only if the name is in the material",
    "no progress, effort or explanation the user did not give you",
    "An edit to one place",
    "A change of tone is made by choosing different words, not by adding more of them",
    "changes the tone only. It does not authorise a promise",
    "Never settle it yourself by calculating or assuming",
    "If everything that matters is clear, return an empty list",
    "When the draft is straightforward, return an empty list",
])
def test_prompt_covers_phase_4_behaviour(passage):
    assert passage in cs.SYSTEM_PROMPT


def test_prompt_does_not_contain_the_evaluation_scenario():
    """Its examples must not give away the answers the live evaluation looks for."""
    for word in ("interview", "fieldwork", "incidence", "70", "150"):
        assert word not in cs.SYSTEM_PROMPT.lower()


def test_client_cannot_send_the_fields_the_server_works_out(client, fake):
    for extra in ({"length_guide": {"current_words": 1}}, {"constraint_kinds": ["content"]}):
        assert first_turn(client, **extra).status_code == 400
    assert fake.calls == []


def test_proposed_evaluation_inputs_are_valid_requests(client, fake):
    """The proposal's scenarios fit the endpoint's limits and are counted correctly. Nothing is sent to a provider."""
    plan = json.loads((EVIDENCE.parent / "phase-4-evaluation" / "scenarios-v1.json").read_text(encoding="utf-8"))
    batch = plan["batch_b"]
    for case in batch["initial"]:
        fake.result = model_turn()
        assert post(client, received_message=case["received_message"], intent=case["intent"]).status_code == 200
    turns = batch["chain_on_H1"]["turns"]
    assert batch["requests_new"] == len(batch["initial"]) + len(turns)
    assert batch["requests_before"] == sum(case["before"] for case in batch["initial"])
    assert plan["batch_a"]["requests"] == len(plan["batch_a"]["scenarios"]) + len(plan["batch_a"]["repeats"])
    assert plan["total_requests"] == plan["batch_a"]["requests"] + batch["requests_new"] + batch["requests_before"]
    assert all(s in RECORDED for s in plan["batch_a"]["scenarios"])


def test_response_gives_one_kind_per_constraint(client, fake):
    data = first_turn(client).json()
    assert len(data["constraint_kinds"]) == len(data["constraints"]) == 2
