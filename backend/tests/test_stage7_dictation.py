"""Smart Dictation after the independent offline run: legitimate corrections that were withheld or offered in a broken form.

Development tests, written with the repair by the agent that made it, on examples of its own. They are not independent
evidence, and no private case was seen. Every answer of "the model" is scripted; no provider is called. A suggestion is
`listed` when the scripted model names it, and `silent` when it only changes its cleaned transcript.

Three things were found on development evidence:

1. The browser's hint for the reviewer (`findSpokenCorrections` in frontend/src/lib/dictation/cleanup.js) has named "make
   that", "scratch that", "I meant" and "or rather" as spoken corrections since Phase 2. The server did not know the
   first three, so the speaker's own correction after them was withheld as a deletion the model had inferred.
2. After "or rather" the "or" was taken for a word of the first version and put back: "sixty five or".
3. A correction of a promise or a modal that the model applied silently ("we will, I mean, we might") was offered with
   the old word put back ("We will" in front of "might attend") and without the second confirmation.

Each repair has its harmful twin here, which stays withheld.
"""
import pytest

import transcript_safety as ts
from test_dictation import clean, cleaner, client, enabled  # noqa: F401 (fixtures)
from test_transcript_safety import ask, words  # noqa: F401 (fixture and helper)


def accepted(transcript, correction):
    """The transcript after this one suggestion was accepted (ASCII examples, so positions are plain indexes)."""
    at = correction["anchors"]["original"]
    return transcript[:at["start"]] + correction["proposed"] + transcript[at["end"]:]


# ---------- 1. Markers of two words ----------

OWN_CORRECTIONS = [
    # transcript, the whole correction, the version the speaker ended on
    ("book a table for six make that eight people at seven", "six make that eight", "eight"),
    ("the review is on tuesday make that wednesday at noon", "tuesday make that wednesday", "wednesday"),
    ("pick me up at five make that five thirty", "five make that five thirty", "five thirty"),
    ("one large coffee make that two large coffees", "one large coffee make that two large coffees", "two large coffees"),
    ("order thirty scratch that thirty five boxes of tiles", "thirty scratch that thirty five", "thirty five"),
    ("see you on monday scratch that tuesday", "monday scratch that tuesday", "tuesday"),
    ("bring the small ladder scratch that the tall ladder", "the small ladder scratch that the tall ladder", "the tall ladder"),
    ("we meet on monday I meant tuesday at ten", "monday I meant tuesday", "tuesday"),
    ("we ordered ninety i meant ninety five chairs", "ninety i meant ninety five", "ninety five"),
    ("send the red folder i meant the blue folder", "the red folder i meant the blue folder", "the blue folder"),
    ("we sold sixty or rather sixty five tickets yesterday", "sixty or rather sixty five", "sixty five"),
    ("it arrives on thursday or rather friday morning", "thursday or rather friday", "friday"),
    ("ask the manager or rather the director", "the manager or rather the director", "the director"),
]


@pytest.mark.parametrize("transcript, original, proposed", OWN_CORRECTIONS, ids=[c[1] for c in OWN_CORRECTIONS])
def test_the_speakers_own_correction_after_a_two_word_marker_is_offered_as_they_said_it(ask, transcript, original, proposed):
    (c,) = ask(transcript, transcript, [(original, proposed, "spoken_correction")])["possible_corrections"]
    assert (c["original"], c["proposed"]) == (original, proposed) and "high_impact" not in c
    assert words(accepted(transcript, c)) == words(transcript.replace(original, proposed))


@pytest.mark.parametrize("transcript, original, proposed", [c for c in OWN_CORRECTIONS if c[1] != c[0]], ids=[c[1] for c in OWN_CORRECTIONS if c[1] != c[0]])
def test_the_same_correction_applied_silently_by_the_model_is_offered_and_never_applied(ask, transcript, original, proposed):
    body = ask(transcript, transcript.replace(original, proposed))
    assert words(body["cleaned_transcript"]) == words(transcript)  # the speaker's words stay until the user decides
    (c,) = body["possible_corrections"]
    assert words(accepted(transcript, c)) == words(transcript.replace(original, proposed))


@pytest.mark.parametrize("transcript, original, proposed", [
    # The same phrases as ordinary words: one statement, or two instructions of which none corrects the other.
    ("please make that payment today", "please make that payment today", "payment today"),
    ("send it today make that payment tomorrow", "send it today make that payment tomorrow", "payment tomorrow"),
    ("we will not ship on monday make that clear to the client", "we will not ship on monday make that clear to the client", "clear to the client"),
    ("that is what i meant tuesday is fine", "that is what i meant tuesday is fine", "tuesday is fine"),
    ("the price holds only if they sign i meant every word", "the price holds only if they sign i meant every word", "every word"),
    ("book the hall for friday scratch that call the caterer first", "book the hall for friday scratch that call the caterer first", "call the caterer first"),
    ("do not restart the server scratch that note", "do not restart the server scratch that note", "note"),
])
def test_the_same_words_in_an_ordinary_sentence_announce_no_correction(ask, transcript, original, proposed):
    listed = ask(transcript, transcript, [(original, proposed, "spoken_correction")])
    assert listed["possible_corrections"] == [] and listed["cleaned_transcript"] == transcript
    (note,) = listed["review_notes"]
    assert "Not offered as a change" in note
    silent = ask(transcript, proposed)
    assert silent["possible_corrections"] == [] and words(silent["cleaned_transcript"]) == words(transcript)
    assert {"left_out", "rejected"} & {flag["kind"] for flag in silent["risk_flags"]}


def test_a_two_word_marker_needs_the_same_thing_said_twice():
    """A repeated word, or a figure or a day on both sides of the marker. Anything else is not read as a correction."""
    same = lambda a, b: ts._same_thing_twice(ts.tokenize(a), ts.tokenize(b))
    assert same("one large coffee", "two large coffees") and same("on tuesday", "wednesday") and same("at five", "at five thirty")
    assert not same("send it today", "payment tomorrow")   # a day on both sides, but not where the two versions meet
    assert not same("please", "payment today") and not same("we will not ship on monday", "clear to the client")
    # Known narrowness, on purpose: a word for a word without anything repeated stays withheld after these three phrases.
    assert not same("the blue", "the green")


def test_a_word_for_a_word_after_make_that_stays_withheld(ask):
    text = "put it in the blue make that the green folder"
    body = ask(text, text, [("blue make that the green", "green", "spoken_correction")])
    assert body["possible_corrections"] == [] and "Not offered as a change" in body["review_notes"][0]


def test_the_single_word_markers_did_not_change(ask):
    for transcript, original, proposed in (("We need forty, sorry, forty-five name badges.", "forty, sorry, forty-five", "forty-five"),
                                           ("The inspection is on 4 August, no, 14 August.", "4 August, no, 14 August", "14 August"),
                                           ("put it in the blue rather the green folder", "blue rather the green", "green"),
                                           ("the deposit is 3500 I mean 5300 payable on arrival", "3500 I mean 5300", "5300")):
        (c,) = ask(transcript, transcript, [(original, proposed, "spoken_correction")])["possible_corrections"]
        assert (c["original"], c["proposed"]) == (original, proposed)


def test_across_a_sentence_break_a_two_word_marker_counts_only_when_the_model_lists_both_versions(ask):
    text = "we completed 70 interviews today. make that 75 interviews"
    (c,) = ask(text, text, [("70 interviews today. make that 75 interviews", "75 interviews", "spoken_correction")])["possible_corrections"]
    assert c["proposed"] == "75 interviews today" and words(accepted(text, c)) == words("we completed 75 interviews today")
    # A bare change of the earlier figure because a figure follows "make that" somewhere later stays withheld, as it was:
    # between sentences the three phrases are ordinary words too often.
    silent = ask(text, "We completed 75 interviews today. Make that 75 interviews.")
    assert silent["possible_corrections"] == [] and words(silent["cleaned_transcript"]) == words(text)
    other = "we invited thirty people. please make that ninety percent clear"
    body = ask(other, other, [("thirty", "ninety", "other")])
    assert body["possible_corrections"] == [] and "change a figure" in body["review_notes"][0]
    assert ask(other, "We invited ninety people. Please make that ninety percent clear.")["possible_corrections"] == []


# ---------- 2. "or rather" ----------

def test_the_or_of_or_rather_belongs_to_the_marker():
    said = ts.tokenize("sixty or rather sixty five")
    assert ts._retake(said, ts.tokenize("sixty five")) == (1, 3)  # the first version is "sixty", not "sixty or"
    assert ts._is_marker(said, 1) and ts._is_marker(said, 2)
    assert not ts._is_marker(ts.tokenize("tea or coffee"), 1)


# ---------- 3. A corrected promise or modal, applied silently ----------

@pytest.mark.parametrize("transcript, cleaned, kinds, named, after", [
    ("we will, I mean, we might attend the fair", "We might attend the fair.", ["commitment"], ["will"], "we might attend the fair"),
    ("we might, I mean, we will attend the fair", "We will attend the fair.", ["uncertainty", "commitment"], ["might"], "we will attend the fair"),
    ("we can, sorry, we cannot deliver on friday", "We cannot deliver on Friday.", ["negation"], ["can"], "we cannot deliver on friday"),
    ("I will, I mean, I will not attend", "I will not attend.", ["negation"], [], "i will not attend"),
    ("we must, I mean, we should file it today", "We should file it today.", ["commitment"], ["must"], "we should file it today"),
])
def test_a_silently_applied_correction_of_how_firmly_something_is_said_needs_the_second_confirmation(ask, transcript, cleaned, kinds, named, after):
    body = ask(transcript, cleaned)
    assert words(body["cleaned_transcript"]) == words(transcript)
    (c,) = body["possible_corrections"]
    # Before: "we will, I mean, we" was offered as "We will", an ordinary change, which gave "We will might attend".
    assert c["high_impact"] == kinds and c["also_removes"] == named
    assert words(accepted(transcript, c)) == words(after)


def test_a_not_further_on_does_not_make_up_for_the_one_the_correction_drops(ask):
    """The harmful twin of the rule above: only the words directly behind the suggestion count as what took its place."""
    text = "we do not ship, sorry, we ship but not today"
    (c,) = ask(text, "We ship but not today.")["possible_corrections"]
    assert c["high_impact"] == ["negation"]
    text = "we might go, sorry, we go if it is not raining"
    (c,) = ask(text, "We go if it is not raining.")["possible_corrections"]
    assert "uncertainty" in c["high_impact"]


def test_a_word_the_correction_only_left_out_is_still_put_back(ask):
    """The rule that was too wide is kept for what it was made for."""
    for transcript, original, proposed, offered in (
            ("we completed 70 interviews today, sorry, we completed 75 interviews", "70 interviews today, sorry, we completed 75 interviews", "75 interviews", "75 interviews today"),
            ("we ship 70 units only, sorry, 75 units", "70 units only, sorry, 75 units", "75 units", "75 units only")):
        (c,) = ask(transcript, transcript, [(original, proposed, "spoken_correction")])["possible_corrections"]
        assert c["proposed"] == offered and "high_impact" not in c


def test_an_ordinary_figure_correction_is_not_marked_because_of_words_further_on(ask):
    text = "we need forty, sorry, forty five name badges and will not need chairs"
    (c,) = ask(text, "We need forty five name badges and will not need chairs.")["possible_corrections"]
    assert "high_impact" not in c and words(accepted(text, c)) == words("we need forty five name badges and will not need chairs")


# ---------- What stays withheld ----------

@pytest.mark.parametrize("transcript, original, proposed", [
    ("we except cards and cash", "except", "accept"),                  # "except" is a word of limitation
    ("I no the answer", "no", "know"),                                  # it would remove a "no"
    ("the patient is doing will after surgery", "will", "well"),        # it would remove a promise word
    ("the affidavit was not arised by the clerk", "not arised", "notarised"),
    ("we need for chairs", "for", "four"),                              # a figure that was not said
    ("send it two the manager", "two", "to"),                           # it would remove a figure
    ("we need forty sorry forty five name badges", "forty sorry forty five", "45"),  # the figure in a form that was not said
])
def test_a_plausible_correction_that_touches_a_protected_word_stays_withheld(ask, transcript, original, proposed):
    body = ask(transcript, transcript, [(original, proposed, "term")])
    assert body["possible_corrections"] == [] and body["cleaned_transcript"] == transcript


# ---------- Found at integration (22 Dec 2026): the second version has to stand right behind the marker ----------

@pytest.mark.parametrize("transcript, original, proposed", [
    # A suggestion that keeps only the day and passes over the word between: two instructions, not a correction.
    ("Send the invoice today make that payment tomorrow.", "today make that payment tomorrow", "tomorrow"),
    ("Pay on Monday make that clear to them on Tuesday.", "Monday make that clear to them on Tuesday", "Tuesday"),
    ("order six boxes scratch that note about eight pallets", "six boxes scratch that note about eight pallets", "eight pallets"),
    ("we meet on monday that is what i meant when i said tuesday", "monday that is what i meant when i said tuesday", "tuesday"),
])
def test_a_suggestion_that_skips_words_behind_a_two_word_marker_is_withheld_as_before(ask, transcript, original, proposed):
    body = ask(transcript, transcript, [(original, proposed, "spoken_correction")])
    assert body["possible_corrections"] == []
    assert words(body["cleaned_transcript"]) == words(transcript)
