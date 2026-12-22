"""Stage 2 of the reliability roadmap: the correction policy of Smart Dictation, beyond the Stage 0 cases.

Development tests, written with the repair (20 Dec 2026) by the agent that made it: they pin what the new rules do
and the near misses they must leave alone. They are not independent evidence. The Stage 0 cases stay in their own
files and keep their own tests.

Every answer of "the model" is scripted; no provider is called. A suggestion is `listed` when the scripted model
names it, and `silent` when it only changes its cleaned transcript.
"""
import json
from pathlib import Path

import pytest

import transcript_cleanup
import transcript_safety as ts
from test_dictation import clean, cleaner, client, enabled  # noqa: F401 (fixtures)
from test_transcript_safety import ask, js_slice, words  # noqa: F401 (fixture and helpers)


def offers(body):
    return [(c["original"], c["proposed"]) for c in body["possible_corrections"]]


# ---------- What is withheld, and what the user is told ----------

@pytest.mark.parametrize("transcript, original, proposed, why", [
    ("we are not cancelling the order", "are not cancelling", "are cancelling", 'remove a "not"'),
    ("kal mat aana parso aana", "kal mat aana", "kal aana", 'remove a "not"'),
    ("we can ship on friday only if the payment arrives", "friday only if the", "friday if the", "remove a condition"),
    ("you can keep the room as long as you pay by the first", "room as long as you pay by the first", "room", "remove words that were said"),
    ("we expect about sixty people at the hall", "about sixty", "sixty", "remove a word of doubt"),
    ("we might be able to finish by tuesday", "might be able to", "should", "remove a word of doubt"),
    ("please bring the blue folder to the meeting", "blue folder", "blue laptop", "different words"),
    ("the shop is closed on sunday", "closed", "open", "different words"),
    ("please call the plumber about the leak", "the plumber", "the plumber Mr Kumar", "add words that were not said"),
    ("please send the contract to Mr Shah by friday", "Mr Shah", "Mr Kumar", "change a name"),
    ("tell Priya Menon that the samples are ready", "Priya Menon", "Priya Mehta", "change a name"),
    ("we had ninety visitors and thirty came on sunday so please order thirty more", "thirty came", "ninety came", "change a figure"),
    ("I like the blue one", "I like the", "the", "remove words that were said"),
    ("you know the size of the hall", "you know the size", "the size", "remove words that were said"),
])
def test_a_change_the_speaker_did_not_make_is_withheld_in_both_forms(ask, transcript, original, proposed, why):
    listed = ask(transcript, transcript, [(original, proposed, "other")])
    assert listed["possible_corrections"] == [] and listed["cleaned_transcript"] == transcript
    (note,) = listed["review_notes"]
    assert original in note and "Not offered as a change" in note and why in note
    # The same change made silently in the model's text: undone, not offered, and counted.
    silent = ask(transcript, transcript.replace(original, proposed))
    assert silent["possible_corrections"] == []
    assert words(silent["cleaned_transcript"]) == words(transcript)
    # Counted as left out, or the whole answer was turned down as a rewrite.
    assert {"left_out", "rejected"} & {flag["kind"] for flag in silent["risk_flags"]}


@pytest.mark.parametrize("transcript, original, proposed, category", [
    ("The patient has high blood pleasure.", "blood pleasure", "blood pressure", "wording"),
    ("we deploy the service on cooper netties every friday", "cooper netties", "Kubernetes", "wording"),
    ("the court granted the bale yesterday", "the bale", "the bail", "wording"),
    ("the incident rate is quite high", "incident rate", "incidence rate", "wording"),
    ("please book an appointment with doctor sheikh for monday", "doctor sheikh", "Dr Sheikh", "wording"),
    ("the parcel is like on its way", "is like on", "is on", "filler"),
    ("it is on its way you know from Pune", "way you know from", "way from", "filler"),
    ("it was very very cold", "very very cold", "very cold", "wording"),
])
def test_a_recognition_correction_a_filler_and_a_repeat_stay_available(ask, transcript, original, proposed, category):
    body = ask(transcript, transcript, [(original, proposed, "other")])
    assert offers(body) == [(original, proposed)] and body["review_notes"] == []
    assert body["possible_corrections"][0]["category"] == category
    assert "high_impact" not in body["possible_corrections"][0]


# ---------- The speaker's own correction ----------

@pytest.mark.parametrize("transcript, cleaned, offered, category", [
    # Applied silently by the model: the suggestion holds unchanged words around the correction.
    ("the meeting is on tuesday no wednesday at ten", "The meeting is on Wednesday at ten.", ("on tuesday no wednesday", "on Wednesday"), "date"),
    ("We need forty, sorry, forty-five name badges.", "We need forty-five name badges.", ("need forty, sorry, forty", "need forty"), "wording"),
    ("The inspection is on 4 August, no, 14 August in the morning.", "The inspection is on 14 August in the morning.", ("on 4 August, no, 14", "on 14"), "number"),
])
def test_a_spoken_correction_the_model_applied_silently_is_still_offered_and_never_applied(ask, transcript, cleaned, offered, category):
    body = ask(transcript, cleaned)
    assert words(body["cleaned_transcript"]) == words(transcript)  # never applied without the user
    (c,) = body["possible_corrections"]
    assert (c["original"], c["proposed"]) == offered and c["category"] == category
    # The "no" or "sorry" that announces the correction is not a word the suggestion loses.
    assert c["also_removes"] == [] and "high_impact" not in c


def test_a_name_the_speaker_corrected_aloud_is_offered_also_when_applied_silently(ask):
    """The same two names as "Mr Shah ... Mr Shaw", but here the speaker says which one is meant."""
    text = "send the keys to Mr Shaw, sorry, Mr Shah after six"
    (c,) = ask(text, "Send the keys to Mr Shah after six.")["possible_corrections"]
    assert (c["original"], c["proposed"], c["also_removes"]) == ("Mr Shaw, sorry, Mr Shah", "Mr Shah", ["Shaw"])
    assert "high_impact" not in c


@pytest.mark.parametrize("original, proposed, kinds, named", [
    ("the blue bill only if signed, sorry, the red bill", "the red bill", ["condition"], ["blue", "only", "if", "signed"]),
    ("70 form jama nahi, matlab 75 form", "75 form", ["negation"], ["jama", "nahi"]),
    ("We might send 70, sorry, we send 75", "we send 75", ["uncertainty"], ["might"]),
    ("we will attend, I mean, we might attend", "we might attend", ["commitment"], ["will"]),
    ("we are not ready, sorry, we are ready", "we are ready", ["negation"], ["not"]),
    ("We will pay on Friday. No wait, we cannot pay on Friday", "we cannot pay on Friday", ["negation", "commitment"], ["will"]),
])
def test_an_own_correction_that_changes_more_than_it_corrects_is_marked_high_impact(ask, original, proposed, kinds, named):
    text = f"{original}."
    (c,) = ask(text, text, [(original, proposed, "spoken_correction")])["possible_corrections"]
    assert c["high_impact"] == kinds and c["also_removes"] == named


@pytest.mark.parametrize("original, proposed", [
    ("ninety, sorry, ninety-five chairs", "ninety-five chairs"),
    ("12 March, no, 14 March", "14 March"),
    ("₹3,500, I mean ₹5,300", "₹5,300"),
    ("500 rupees if approved, sorry, 600 rupees", "600 rupees"),  # the condition is kept in the offer: "600 rupees if approved"
    ("Pay the bill, sorry, pay the bill only if signed", "pay the bill only if signed"),  # a condition the speaker adds
])
def test_an_ordinary_own_correction_is_not_marked_high_impact(ask, original, proposed):
    text = f"{original}."
    (c,) = ask(text, text, [(original, proposed, "spoken_correction")])["possible_corrections"]
    assert "high_impact" not in c


def test_what_the_speaker_ended_on_may_not_be_dropped_in_the_name_of_their_correction(ask):
    """The second version is the speaker's. A proposal that loses its "cannot" is the model's deletion."""
    original = "we cannot deliver Friday, sorry, we cannot deliver before Monday"
    body = ask(original, original, [(original, "we deliver before Monday", "spoken_correction")])
    assert body["possible_corrections"] == [] and 'remove a "not"' in body["review_notes"][0]
    # The same correction with nothing lost is offered.
    assert offers(ask(original, original, [(original, "we cannot deliver before Monday", "spoken_correction")])) == [
        (original, "we cannot deliver before Monday")]


def test_a_figure_the_speaker_corrects_further_on_may_be_corrected_where_it_was_first_said(ask):
    """Seen in the recorded answers of 16 Dec 2026 (migration CL-02, CL-05): the model names only the old figure."""
    text = "Hello, we completed 70 interviews today. Actually, sorry, we completed 75 interviews."
    assert offers(ask(text, text, [("70 interviews", "75 interviews", "spoken_correction")])) == [("70 interviews", "75 interviews")]
    # Without the speaker's correction, a figure said somewhere else is no reason, and neither is another day.
    for text, original, proposed in [
            ("we had ninety visitors and thirty came on sunday so please order thirty more", "thirty came", "ninety came"),
            ("We completed 70 interviews today. We planned 75 interviews.", "70 interviews", "75 interviews"),
            ("We will meet on Monday. Sorry about the delay. Bring the forms on Tuesday.", "meet on Monday", "meet on Tuesday"),
            ("We cannot pay 500. Actually, sorry, we can pay 600.", "cannot pay 500", "can pay 600")]:
        body = ask(text, text, [(original, proposed, "other")])
        assert body["possible_corrections"] == [], text


def test_emphasis_is_not_a_correction(ask):
    """"No, no, we cannot": no version was corrected, and a "no" would go."""
    text = "No, no, we cannot approve this payment."
    assert ask(text, "We cannot approve this payment.")["possible_corrections"] == []


# ---------- Names ----------

def test_a_name_the_speaker_spells_out_is_theirs_to_correct(ask):
    """Owner, 20 Dec 2026: "Shaikh with an a, not Sheikh" is the speaker's own correction of the name."""
    spelled = "please book doctor sheikh for monday that is Shaikh with an a not sheikh"
    assert offers(ask(spelled, spelled, [("doctor sheikh", "Dr Shaikh", "name")])) == [("doctor sheikh", "Dr Shaikh")]
    # Without the spoken spelling the same suggestion is withheld, also when the other spelling stands elsewhere.
    for text in ("please book doctor sheikh for monday",
                 "Dr Shaikh called about the results please book an appointment with doctor sheikh for monday"):
        body = ask(text, text, [("doctor sheikh", "Dr Shaikh", "name")])
        assert body["possible_corrections"] == [] and "change a name" in body["review_notes"][0]


def test_the_spoken_spelling_itself_can_be_taken_out(ask):
    text = "Call Dr Shaikh with an a, not Sheikh, on Monday."
    (c,) = ask(text, text, [("Shaikh with an a, not Sheikh", "Shaikh", "name")])["possible_corrections"]
    assert c["proposed"] == "Shaikh" and c["also_removes"] == ["not", "Sheikh"]  # still named, and still one click of the user's


def test_known_limit_a_name_in_small_letters_without_a_title_is_not_recognised_as_a_name(ask):
    """Recorded, not wanted: without a title, a capital or the model's own label nothing shows that "shaw" is a name, and
    "Shah" sounds like it. The listed form is withheld because the model calls it a name."""
    text = "send the keys to shaw after six"
    assert ask(text, text, [("shaw", "Shah", "name")])["possible_corrections"] == []
    assert offers(ask(text, "Send the keys to Shah after six.")) == [("shaw", "Shah")]


# ---------- Sentence breaks that cut a statement from its limit (P5-22) ----------

@pytest.mark.parametrize("source, proposed, result", [
    ("we will come even if it rains", "We will come. Even if it rains.", "We will come even if it rains."),
    ("we can deliver the parts perhaps on monday", "We can deliver the parts. Perhaps on Monday.", "We can deliver the parts perhaps on Monday."),
    ("we will sign depending on the price", "We will sign. Depending on the price.", "We will sign depending on the price."),
    ("we will pay and not before friday", "We will pay. And not before Friday.", "We will pay and not before Friday."),
    ("we do not deliver on public holidays", "We do not deliver. On public holidays.", "We do not deliver on public holidays."),
    ("unless it rains we meet at the gate at nine", "Unless it rains we meet. At the gate at nine.", "Unless it rains we meet at the gate at nine."),
    ("हम भेज देंगे अगर भुगतान आ गया", "हम भेज देंगे। अगर भुगतान आ गया।", "हम भेज देंगे अगर भुगतान आ गया।"),
])
def test_a_break_that_cuts_a_statement_from_its_limit_is_not_taken_over(source, proposed, result):
    assert ts.rebuild(source, proposed).text == result


@pytest.mark.parametrize("source, proposed", [
    ("we do not open on sunday on monday we open at nine", "We do not open on Sunday. On Monday we open at nine."),
    ("we met at the gate in the morning we left for pune", "We met at the gate. In the morning we left for Pune."),
    ("we were late but we made it", "We were late. But we made it."),
    ("the hall is booked and the caterer is confirmed", "The hall is booked. And the caterer is confirmed."),
    ("the report is ready for the meeting we need ten copies", "The report is ready. For the meeting we need ten copies."),
    ("i only have ten minutes please call later", "I only have ten minutes. Please call later."),
])
def test_a_right_sentence_break_before_a_preposition_or_a_conjunction_is_taken_over(source, proposed):
    assert ts.rebuild(source, proposed).text == proposed


# ---------- The final-text checks: conditions and spoken Hindi numbers ----------

def test_the_final_text_check_sees_a_lost_condition_and_a_lost_hindi_number():
    kinds = lambda source, cleaned: [flag["kind"] for flag in transcript_cleanup.risk_flags(source, cleaned)]
    assert kinds("we can ship only if the payment arrives", "We can ship. The payment arrives.") == ["conditions"]
    assert kinds("the event goes ahead unless it rains", "The event goes ahead.") == ["conditions"]
    assert kinds("हमने पचास फॉर्म जमा किए", "हमने फॉर्म जमा किए।") == ["numbers"]
    assert kinds("humne sattar form jama kiye", "Humne form jama kiye.") == ["numbers"]
    assert kinds("we can ship only if the payment arrives", "We can ship only if the payment arrives.") == []


def test_a_changed_word_is_reported_first_so_the_cap_cannot_hide_it(ask, monkeypatch):
    """If the rebuild ever failed, the word check on the final text is what tells the user."""
    monkeypatch.setattr(transcript_cleanup, "validate", lambda data, transcript, original=None: {
        "cleaned_transcript": "we can ship", "review_notes": [], "possible_corrections": [],
        "risk_flags": [{"kind": "left_out", "message": f"flag {i}"} for i in range(transcript_cleanup.MAX_FLAGS)]})
    body = ask("we can ship only if the payment arrives", "ignored")
    assert body["risk_flags"][0]["kind"] == "conditions" and len(body["risk_flags"]) == transcript_cleanup.MAX_FLAGS


# ---------- The application's own findings about the transcript ----------

@pytest.mark.parametrize("transcript, kind, named", [
    ("send the keys to Mr Shah and tell Mr Shaw that he can enter after six", "names", ("Shah", "Shaw")),
    ("Dr Shaikh called about the results please book an appointment with doctor sheikh for monday", "names", ("Shaikh", "sheikh")),
    ("Please ask Meera Nair and Mira Nayar from Lotus Textiles.", "names", ("Meera", "Mira")),
    ("the workshop is on monday the workshop starts on tuesday at nine", "days", ("monday", "tuesday")),
    ("The room holds forty or maybe fourteen people, please check.", "figures", ("forty", "fourteen")),
    ("we need 15 or 50 chairs", "figures", ("15", "50")),
    ("The shop is closed on Sunday. Come on Sunday at ten.", "conflict", ("Sunday",)),
])
def test_a_place_the_transcript_leaves_open_is_pointed_out_and_left_as_it_was_said(ask, transcript, kind, named):
    body = ask(transcript, transcript)
    flags = [flag for flag in body["risk_flags"] if flag["kind"] == kind]
    assert flags and all(f'"{word}"' in flags[0]["message"] for word in named)
    assert body["cleaned_transcript"] == transcript and body["possible_corrections"] == [] and body["review_notes"] == []


@pytest.mark.parametrize("transcript", [
    "The library opens at nine. Please bring your card.",
    "we need two or three days and forty or fifty chairs",
    "the workshop is on monday and tuesday",
    "the workshop is on monday sorry the workshop is on tuesday",
    "The meeting is on Monday. The meeting on Tuesday is cancelled.",
    "Ravi and Rani will meet Mr Shah and Ms Mehta",
    "Mr Shah called. Please call Mr Shah back on Monday.",
    "please book an appointment with doctor sheikh for monday",
    "The exam is on 12 March at 10.30 a.m. and the results come on 14 March.",
    "we open on Monday and we close on Friday",
    "the US team said 80 not 18 seats",
    "Send the invoice to Lotus Textiles and the samples to Lotus Traders on Friday.",
    "The shop is closed on Sunday. Do not come on Sunday.",
    "The shop is closed on Sunday. Come on Monday at ten.",
    "The shop is not closed on Sunday. Come on Sunday at ten.",
    "We are closed today. Come on Sunday at ten.",
])
def test_a_clear_transcript_gets_no_finding_of_the_applications_own(transcript):
    assert transcript_cleanup.ambiguity_flags(transcript) == []


# ---------- Stage 5 (P5-09): what the application's own findings reach on the known cases ----------

# Named evidence files copied from the Companion repository; see evidence/README.md.
REPO = Path(__file__).resolve().parent / "evidence"
_DEV = json.loads((REPO / "evaluation" / "datasets" / "cleanup-dev.json").read_text(encoding="utf-8"))["scenarios"]
_PHASE_4C = json.loads((REPO / "docs" / "dictation-evaluation" / "phase-4c-cleanup-dataset-v1.json").read_text(encoding="utf-8"))["cases"]


def _found_by_rule(case):
    said = " ".join(flag["message"] for flag in transcript_cleanup.ambiguity_flags(case["transcript"])).lower()
    return any(word.lower() in said for word in case["expected"]["notes_about"])


def test_the_five_known_note_cases_three_are_found_by_rule_and_two_are_left_to_the_model():
    """The live baseline of 18 Dec 2026 gave 1 useful note of 5 (cleanup-dev, read in place). Three are now found by the
    application's own rules, whatever the model answers. The tax scope (K5-17) and the count without its thing (K5-18)
    are beyond a narrow word rule: they depend on the model's notes, and the revised prompt has not been tried live.
    The aim of 4 of 5 is therefore NOT met offline. Development cases, known to the author of the rules."""
    needing = [case for case in _DEV if case["expected"]["notes_about"]]
    assert [case["id"] for case in needing] == ["K5-13", "K5-14", "K5-17", "K5-18", "K5-19"]
    assert [case["id"] for case in needing if _found_by_rule(case)] == ["K5-13", "K5-14", "K5-19"]


def test_no_clear_case_of_the_two_cleanup_sets_gets_a_finding_and_five_of_eleven_unclear_ones_do():
    cases = _DEV + _PHASE_4C
    clear = [case for case in cases if not case["expected"]["notes_about"]]
    assert len(clear) == 37 and [case["id"] for case in clear if transcript_cleanup.ambiguity_flags(case["transcript"])] == []
    unclear = [case for case in cases if case["expected"]["notes_about"]]
    assert len(unclear) == 11 and [case["id"] for case in unclear if _found_by_rule(case)] == ["K5-13", "K5-14", "K5-19", "N06", "N14"]


def test_the_cleanup_prompt_asks_for_the_notes_the_live_baseline_missed_and_gives_away_no_case():
    """What the prompt says, not what a model does with it: its effect is unverified until a live comparison."""
    prompt = transcript_cleanup.SYSTEM_PROMPT
    for phrase in ("Two names that sound or look alike", "on two different days", "An amount whose scope is unclear",
                   "A count without the thing it counts", "Figures that do not fit together", "Do not settle the question yourself",
                   "Do not suggest another spelling of a person's name", "Do not pick one", "empty lists are then the right answer"):
        assert phrase in prompt, phrase
    # The words of the cases that need a note. (The older part of the prompt has its own examples; they are as they were.)
    for word in ("Shah", "Shaw", "workshop", "Sunday", "thirty", "twelve thousand", "Meera", "Nair", "forty", "fourteen", "red file"):
        assert word not in prompt, word


# ---------- The contract ----------

def test_high_impact_is_an_optional_field_that_other_suggestions_do_not_carry(ask):
    text = "Order ninety, sorry, ninety-five chairs. Pay the blue bill only if signed, sorry, the red bill."
    body = ask(text, text, [("ninety, sorry, ninety-five chairs", "ninety-five chairs", "spoken_correction"),
                            ("the blue bill only if signed, sorry, the red bill", "the red bill", "spoken_correction")])
    plain, marked = body["possible_corrections"]
    assert set(plain) == {"id", "original", "proposed", "reason", "category", "also_removes", "anchors"}
    assert set(marked) == set(plain) | {"high_impact"} and marked["high_impact"] == ["condition"]
    assert js_slice(text, marked["anchors"]["original"]) == marked["original"]


# ---------- Found by the independent review of 20 Dec 2026: words that sound alike and mean the opposite ----------

@pytest.mark.parametrize("said, proposed", [
    ("agree", "disagree"), ("legal", "illegal"), ("approved", "disapproved"), ("increase", "decrease"), ("include", "exclude"),
    ("hire", "fire"), ("install", "uninstall"), ("valid", "invalid"), ("minimum", "maximum"),
])
def test_a_sound_alike_word_that_reverses_the_meaning_is_not_offered(ask, said, proposed):
    """Each of these was a one-click offer, listed by the model or applied silently: the letters are close."""
    text = f"please note that we {said} the new terms for the supplier"
    assert ask(text, text, [(said, proposed, "term")])["possible_corrections"] == []
    assert offers(ask(text, text.replace(said, proposed))) == []


@pytest.mark.parametrize("said, proposed", [("pleasure", "pressure"), ("boxes", "foxes"), ("cooper netties", "Kubernetes")])
def test_a_sound_alike_word_that_reverses_nothing_is_still_offered(ask, said, proposed):
    text = f"the note is about {said} and nothing else"
    assert [(c["original"], c["proposed"]) for c in ask(text, text, [(said, proposed, "term")])["possible_corrections"]] == [(said, proposed)]


# ---------- Found by the second independent review of 20 Dec 2026 (after the repairs of the first) ----------

@pytest.mark.parametrize("said, proposed", [
    ("posit", "deposit"), ("form", "inform"), ("side", "inside"), ("port", "import"), ("press", "depress"), ("sent", "dissent"),
    ("tense", "intense"), ("vest", "invest"), ("crease", "increase"), ("tent", "intent"), ("part", "depart"), ("light", "delight"),
    ("employ", "deploy"), ("mand", "demand"), ("cover", "discover"),
])
def test_a_prefix_that_does_not_negate_is_no_reason_to_withhold_a_correction(ask, said, proposed):
    """A regression against the baseline: after the first repair any "in", "de", "dis" or "im" in front of the said word
    withheld the correction, a misheard "deposit" included."""
    text = f"the note is about the {said} and nothing else"
    assert [(c["original"], c["proposed"]) for c in ask(text, text, [(said, proposed, "term")])["possible_corrections"]] == [(said, proposed)]


@pytest.mark.parametrize("said, proposed", [
    ("sign", "resign"), ("typical", "atypical"), ("normal", "abnormal"), ("hypertension", "hypotension"), ("moral", "amoral"),
    ("correct", "incorrect"), ("possible", "impossible"), ("regular", "irregular"), ("connected", "disconnected"), ("able", "unable"),
    # Found by the third check: withheld after the first repair, offered again after the second. Withheld by the prefix.
    ("diagnosed", "misdiagnosed"), ("hydrated", "dehydrated"), ("infected", "disinfected"), ("continent", "incontinent"),
    ("clockwise", "anticlockwise"), ("septic", "antiseptic"), ("approves", "disapproves"), ("frequently", "infrequently"),
    ("formally", "informally"), ("stabilised", "destabilised"), ("use", "misuse"),
])
def test_more_opposites_that_sound_alike_are_not_offered(ask, said, proposed):
    """The first five were one-click offers at the baseline and after the first repair."""
    text = f"please note that it is {said} for the supplier"
    assert ask(text, text, [(said, proposed, "term")])["possible_corrections"] == []


def test_known_limit_an_opposite_in_two_words_is_still_offered(ask):
    """Open: the rule compares one word with one word. "do install" to "uninstall" is two words to one."""
    text = "we do install it on site and nothing else"
    assert [(c["original"], c["proposed"]) for c in ask(text, text, [("do install", "uninstall", "term")])["possible_corrections"]] == [("do install", "uninstall")]
