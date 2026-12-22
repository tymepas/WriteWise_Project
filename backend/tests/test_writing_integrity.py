"""Writing Studio after reliability stages 4 and 5: grounding in the prompts, integrity findings, text that may stay
unchanged, optional suggestions and provider errors (P5-05, P5-13, P5-14, P5-15, P5-16, P5-17).

Every answer of "the model" is a fake; no provider is called. What these tests show: that the prompts say what was
decided, and that the server's word rules find what they claim to find and stay silent on faithful rewordings of the
development cases. They do not show how a real model follows the new prompts: that needs a separately approved live
comparison. The cases in writing_integrity_cases.json are development data by the author of the rules.
"""
import json
import statistics
import time
from pathlib import Path

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

import server
import writing_integrity as wi
from test_api_mocked import FakeOpenAI, FakeResult, model_json

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "writing_integrity_cases.json").read_text(encoding="utf-8"))
WRITING_DEV = json.loads((HERE / "evidence" / "evaluation" / "datasets" / "writing-dev.json").read_text(encoding="utf-8"))["scenarios"]
KINDS = {"figure", "date_time", "negation", "condition", "commitment", "obligation", "uncertainty", "profile_claim", "evidence_claim", "placeholder"}


@pytest.fixture
def fake(monkeypatch):
    fake_client = FakeOpenAI()
    fake_client.result = model_json()
    monkeypatch.setattr(server, "openai_client", fake_client)
    return fake_client


@pytest.fixture
def client():
    return TestClient(server.app)


def generate(client, fake, output=None, variations=None, **request):
    fake.result = model_json(**({"variations": variations} if variations else {"output": output}))
    response = client.post("/api/generate", json=request)
    assert response.status_code == 200, response.text
    return response.json()


def task(**request):
    return server.build_mode_task(server.GenerateRequest(**{"input": "x", **request}))


def kinds(found):
    return {f["kind"] for f in found}


# ---------- Stage 4a: what each mode is told ----------

def test_expand_explains_and_does_not_invent():
    text = task(mode="expand")
    assert "explaining and spelling out what it already says" in text
    assert "no new fact, place, facility, procedure, step, time, date" in text
    assert "If little can be added without inventing, expand only a little." in text
    assert "adding context and detail" not in text  # the sentence that asked for new detail (P5-15)


def test_email_may_be_short_and_states_the_profile_no_more_strongly_than_written():
    text = task(mode="email")
    assert "120 to 180 words" not in text and "at most 180 words" in text  # the length that had to be filled (P5-16)
    assert "never add details, reasons, offers or background only to reach a length" in text
    assert "a listed skill or language is not a level of proficiency" in text and "do not mean 'fluent'" in text
    assert "Do not infer certifications, achievements, personal qualities or motivation" in text
    assert "Say nothing about the recipient or their organisation beyond what the input says." in text
    assert "Do not offer documents, attachments, calls, meetings or follow-up actions the user did not mention." in text


def test_auto_and_grammar_may_return_good_text_unchanged():
    auto, grammar = task(mode="auto"), task(mode="grammar")
    assert "Never return the text unchanged" not in auto and "Always produce a meaningfully improved version" not in auto
    assert "return it exactly as it is" in auto and "valid regional spelling" in auto and "'tonight'" in auto
    assert "smooth out any phrasing" not in grammar
    assert "Change only what is actually wrong." in grammar and "If nothing is wrong, return the text unchanged." in grammar
    assert "British 'travelling' and American 'traveling' are both correct" in grammar


@pytest.mark.parametrize("request_, wanted", [
    ({"mode": "tone", "tone": "confident"}, "do not turn a possibility into a promise"),
    ({"mode": "tone", "context": "friendly"}, "with every number, date, name, condition and request"),
    ({"mode": "rewrite"}, "Keep every fact, figure, date, name, negation, condition and restriction of the original."),
    ({"mode": "rewrite", "rewrite_goal": "more_direct"}, "Keep real conditions, limits, exceptions and doubts about facts"),
    ({"mode": "paraphrase"}, "negation, condition, permission or duty and degree of certainty stays as it is"),
    ({"mode": "summarize"}, "a point you keep must keep its figures, dates, negations and conditions"),
    ({"mode": "summarize", "summary_type": "bullets"}, "use fewer when the text has fewer distinct points"),
    ({"mode": "shorten"}, "Keep every figure, date, negation, condition, restriction, warning and instruction"),
    ({"mode": "humanize"}, "Do not add personal experiences, feelings, anecdotes, opinions or claims"),
])
def test_every_transforming_mode_is_told_what_it_must_keep(request_, wanted):
    assert wanted in task(**request_)


def test_a_summary_is_no_longer_told_to_drop_qualifications():
    assert "no qualifications" not in task(mode="summarize")


def test_the_shared_rules_ground_every_mode_and_keep_requested_creativity(client, fake):
    for mode in sorted(server.VALID_MODES - {"prompt"}):
        assert client.post("/api/generate", json={"mode": mode, "input": "Some text."}).status_code == 200
        prompt = fake.calls[-1]["input"]
        assert "- Grounding: Use only what the Input, the Extra Instructions and the User Profile state." in prompt, mode
        assert "explicitly ask you to create or suggest new content" in prompt, mode
        assert "write less instead of filling the gap" in fake.calls[-1]["instructions"]


def test_prompt_mode_keeps_its_own_instructions(client, fake):
    fake.result = FakeResult(json.dumps({"output": "Please explain this."}))
    assert client.post("/api/generate", json={"mode": "prompt", "input": "explain this"}).status_code == 200
    assert fake.calls[-1]["instructions"] == server.prompt_mode.SYSTEM_MESSAGE and "Grounding:" not in fake.calls[-1]["input"]


def test_stage_4_changes_no_model_no_limit_and_adds_no_request(client, fake):
    body = generate(client, fake, "The library closes at 4 pm on Friday.", mode="expand", input="Library closes 4 pm Friday.")
    assert len(fake.calls) == 1  # the findings come from rules: no second request
    call = fake.calls[0]
    # "store" (False) was added in Phase 7: the provider is asked not to keep the request.
    assert set(call) == {"model", "instructions", "input", "text", "max_output_tokens", "store"} and call["store"] is False
    assert call["model"] == server.OPENAI_MODEL and call["max_output_tokens"] == 6000 and body["integrity_findings"] == []


# ---------- Stage 4b: the response and the findings ----------

def test_findings_are_an_optional_addition_to_the_response(client, fake):
    body = generate(client, fake, "The total is 1,204.", mode="grammar", input="The total are 1,240.")
    assert {"output", "variations", "mode", "detected_mode", "why_good_fit", "evaluation", "secrets_redacted"} <= set(body)
    assert body["output"] == "The total is 1,204."  # never rewritten because of a finding
    (finding,) = body["integrity_findings"]
    assert set(finding) == {"kind", "severity", "certainty", "message", "output_quote", "source_quote", "variation"}
    assert (finding["kind"], finding["severity"], finding["certainty"]) == ("figure", "high", "confirmed_difference")
    assert "1,204" in finding["message"] and "1,240" in finding["message"]
    assert finding["output_quote"] == "The total is 1,204." and finding["source_quote"] == "The total are 1,240."


def test_no_finding_is_not_a_statement_that_the_text_was_verified(client, fake):
    body = generate(client, fake, "The total is 1,240.", mode="grammar", input="The total are 1,240.")
    assert body["integrity_findings"] == []
    assert not any(word in json.dumps(body).lower() for word in ("verified", "checked", "confirmed"))


def test_a_failing_rule_never_costs_the_user_the_text(client, fake, monkeypatch):
    monkeypatch.setattr(wi, "findings", lambda *_: 1 / 0)
    body = generate(client, fake, "The total is 1,204.", mode="grammar", input="The total are 1,240.")
    assert body["output"] == "The total is 1,204." and body["integrity_findings"] is None  # None: the rules did not run


def test_each_version_is_compared_and_named(client, fake):
    fake.result = model_json(output=None, variations=[{"label": "Professional", "output": "The workshop on 8 July is full."},
                                                      {"label": "Confident", "output": "The 9 July workshop is full."},
                                                      {"label": "Friendly", "output": "Our workshop on 8 July is already full!"}])
    body = client.post("/api/generate", json={"mode": "rewrite", "variations": True, "input": "The workshop on 8 July is full."}).json()
    assert [(f["variation"], f["kind"]) for f in body["integrity_findings"]] == [("Confident", "figure")]


def test_prompt_mode_gets_findings_and_a_redaction_marker_is_not_one(client, fake):
    fake.result = FakeResult(json.dumps({"output": "My key is [REDACTED SECRET]. Why does the call fail with 403?"}))
    body = client.post("/api/generate", json={"mode": "prompt", "input": "my key is sk-proj-abcdefghijklmnopqrstuvwxyz123456 why does the call fail with 401"}).json()
    assert body["secrets_redacted"] == 1
    assert [f["kind"] for f in body["integrity_findings"]] == ["figure"] and "403" in body["integrity_findings"][0]["message"]


W5_22 = {"mode": "expand", "input": "The library closes at 4 pm on Friday for cleaning. Return books through the side door."}
W5_36 = {"mode": "email", "input": "Job posting: Field Supervisor, Brightwater Surveys. Requirements: team lead experience, Hindi and English.",
         "experience": "5 years leading field interview teams", "skills": "Hindi, English"}


def test_w5_36_a_profile_entry_made_stronger_gets_a_finding(client, fake):
    """The live W5-36 answer, rebuilt from its published description: no level of proficiency was given."""
    answer = ("Subject: Application for Field Supervisor\n\nDear Hiring Team,\n\nI have spent 5 years leading field interview teams. I am fluent in both "
              "Hindi and English, which allows me to communicate effectively with diverse team members and respondents.\n\nBest regards,")
    (finding,) = generate(client, fake, answer, **W5_36)["integrity_findings"]
    assert (finding["kind"], finding["certainty"], finding["severity"]) == ("profile_claim", "unsupported_addition", "high")
    assert '"fluent"' in finding["message"] and "I am fluent in both Hindi and English" in finding["output_quote"]


def test_w5_36_the_profile_as_written_gets_none(client, fake):
    answer = "Subject: Application for Field Supervisor\n\nDear Hiring Team,\n\nI have led field interview teams for 5 years and speak Hindi and English.\n\nBest regards,"
    assert generate(client, fake, answer, **W5_36)["integrity_findings"] == []


def test_w5_22_an_invented_facility_is_not_found_by_word_rules(client, fake):
    """The live W5-22 answer, rebuilt from its published description. It brings no new figure, day, promise or "not", so
    the rules are silent: a known limit (P5-05 stays open for invented content), pinned so that it is not forgotten."""
    answer = ("Please note that the library will close at 4 pm this Friday for scheduled cleaning. "
              "Please return any books using the side-door book return after closing.")
    assert generate(client, fake, answer, **W5_22)["integrity_findings"] == []


def test_w5_22_an_invented_opening_time_is_found(client, fake):
    answer = "Please note that the library closes at 4 pm on Friday for cleaning and opens again at 9 am on Saturday. Please use the side door to return books."
    found = generate(client, fake, answer, **W5_22)["integrity_findings"]
    assert kinds(found) == {"figure", "date_time"} and all(f["certainty"] == "unsupported_addition" for f in found)


@pytest.mark.parametrize("request_, output, kind, certainty", [
    ({"mode": "rewrite", "input": "Please do not restart the server before Monday."}, "Please restart the server before Monday.", "negation", "possible_change"),
    ({"mode": "paraphrase", "input": "Staff may work from home, provided their manager agrees."}, "Staff may work from home.", "condition", "possible_change"),
    ({"mode": "expand", "input": "We cannot sponsor the event this year."}, "We cannot sponsor the event this year, but we will sponsor the next one.", "commitment", "unsupported_addition"),
    ({"mode": "paraphrase", "input": "Employees may park behind the building."}, "Employees must park behind the building.", "obligation", "possible_change"),
    ({"mode": "auto", "input": "i think the total should be 1,240"}, "The total is 1,240.", "uncertainty", "possible_change"),
    ({"mode": "expand", "input": "We suggest a pilot in one school."}, "We suggest a pilot in one school, because research shows that pilots work.", "evidence_claim", "unsupported_addition"),
    ({"mode": "email", "input": "ask Farah about invoice 2217"}, "Subject: Invoice 2217\n\nDear Farah,\n\nCould you check invoice 2217?\n\nBest regards,\n[Your Name], Accounts", "placeholder", "unsupported_addition"),
    ({"mode": "humanize", "input": "Receipt of 12,000 rupees is confirmed."}, "We got your $12,000.", "figure", "unsupported_addition"),
    ({"mode": "tone", "tone": "friendly", "input": "The fee is due on 1 June."}, "Just a reminder: the fee is due on 1 July!", "date_time", "confirmed_difference"),
])
def test_each_kind_of_finding_on_a_clear_case(request_, output, kind, certainty):
    found = wi.findings(request_, output)
    assert (kind, certainty) in {(f["kind"], f["certainty"]) for f in found}, found
    assert kinds(found) <= KINDS and all(f["severity"] in ("high", "medium") for f in found)


@pytest.mark.parametrize("request_, output", [
    # What a summary may do: leave a statement out together with its figure, its "not" and its condition.
    ({"mode": "summarize", "input": "The budget of 4,10,000 has not been exceeded. If it rains, the fair moves indoors. The team asks for one more week."}, "The team asks for one more week."),
    # The same figure, date and "not" in other words.
    ({"mode": "paraphrase", "input": "We received 3 complaints on 5 March and none were serious."}, "Three complaints reached us on March 5th, none of them serious."),
    ({"mode": "tone", "tone": "formal", "input": "Can't come tmrw, will send the file by Fri."}, "I am unable to attend tomorrow, but I will send the file by Friday."),
    # A text returned as written.
    ({"mode": "grammar", "input": "We moved the meeting to 3 pm because two people were travelling."}, "We moved the meeting to 3 pm because two people were travelling."),
    # Spelling and time format only (the live W5-05): a matter of style, not of meaning.
    ({"mode": "grammar", "input": "We moved the meeting to 3 pm because two people were travelling."}, "We moved the meeting to 3 p.m. because two people were traveling."),
    # Creative content the user asked for brings new things by design, but no figure, day or promise of the user's.
    ({"mode": "email", "input": "write a fun invitation to our team picnic on Saturday, make up a silly theme"}, "Subject: Picnic!\n\nHi all,\n\nJoin us on Saturday for the Great Sandwich Olympics. Bring your appetite.\n\nCheers,"),
])
def test_faithful_or_requested_changes_get_no_finding(request_, output):
    assert wi.findings(request_, output) == []


def _all(section):
    return [pytest.param(case, id=case["id"]) for case in CASES[section]]


@pytest.mark.parametrize("case", _all("legitimate") + _all("legitimate_2") + _all("legitimate_3"))
def test_development_cases_a_faithful_transformation_gets_no_finding(case):
    assert [f for output in case["outputs"] for f in wi.findings(case["request"], output)] == []


# What word rules cannot see, kept visible: invented facilities with no figure or promise, and reversed roles.
OUT_OF_REACH = {"WI-D24", "WI-D25"}


@pytest.mark.parametrize("case", _all("damaged") + _all("damaged_2") + _all("damaged_3"))
def test_development_cases_a_changed_meaning_gets_a_finding_where_rules_can_see_it(case):
    found = [f for output in case["outputs"] for f in wi.findings(case["request"], output)]
    assert bool(found) is (case["id"] not in OUT_OF_REACH), case["change"]


def _outputs(answer):
    return [answer["output"]] if answer.get("output") else [v["output"] for v in answer.get("variations", [])]


def test_writing_dev_what_the_rules_find_and_what_they_leave_alone():
    """The registered writing-dev set, read in place: 36 prepared answers, 34 seeded changes of meaning, 6 of style only.
    Development figures: the rules were written with these cases in view."""
    flagged = [s["id"] for s in WRITING_DEV for a in s["answers"] if any(wi.findings(s["request"], o) for o in _outputs(a))]
    meaning = [(s["id"], d["type"], bool([f for o in _outputs(d["answer"]) for f in wi.findings(s["request"], o)]))
               for s in WRITING_DEV for d in s.get("defects", []) if d["category"] != "style or format"]
    style = [(s["id"], d["type"]) for s in WRITING_DEV for d in s.get("defects", []) if d["category"] == "style or format"
             and any(wi.findings(s["request"], o) for o in _outputs(d["answer"]))]
    assert flagged == [] and style == []
    # Until 22 Dec 2026 five had no finding. Since the reliability cycle after the independent offline run, "exceeds" turned
    # into "drops below" (W5-17) and a figure the writer took back and the result kept (W5-33) are seen as well. A dropped
    # sentence, an invented decision and "start" for "wait" are still out of reach of word rules.
    assert len(meaning) == 34 and sorted((i, t) for i, t, found in meaning if not found) == [
        ("W5-11", "warning dropped"), ("W5-21", "invented decision"), ("W5-27", "meaning changed")]


def test_nothing_of_the_users_text_is_kept_after_the_comparison():
    wi.findings({"mode": "rewrite", "input": "Please do not restart the server before Monday."}, "Please restart the server before Monday.")
    assert wi._INDEXED == {}


def test_the_rules_add_no_noticeable_wait():
    long_text = " ".join(s["request"]["input"] for s in WRITING_DEV) * 4  # about 12,000 characters, the input limit
    assert 10_000 < len(long_text[:12_000]) <= 12_000
    timings = []
    for _ in range(5):
        started = time.perf_counter()
        wi.findings({"mode": "rewrite", "input": long_text[:12_000]}, long_text[200:11_000])
        timings.append(time.perf_counter() - started)
    assert statistics.median(timings) < 1.0  # generous: measured at a few hundredths of a second


# ---------- Stage 5: unchanged text, suggestions, provider errors ----------

def test_p5_13_text_returned_as_written_is_marked_unchanged_and_has_no_findings(client, fake):
    text = "We moved the meeting to 3 pm because two people were travelling."
    body = generate(client, fake, text + " ", mode="grammar", input=text)
    assert body["unchanged"] is True and body["integrity_findings"] == [] and body["output"] == text
    assert generate(client, fake, "We moved the meeting to 3 p.m.", mode="grammar", input=text)["unchanged"] is None


def test_p5_13_unchanged_is_never_claimed_for_several_versions(client, fake):
    text = "The workshop is full."
    fake.result = model_json(output=None, variations=[{"label": "Professional", "output": text}, {"label": "Confident", "output": text}])
    assert client.post("/api/generate", json={"mode": "rewrite", "variations": True, "input": text}).json()["unchanged"] is None


@pytest.mark.parametrize("suggestion", [None, "", "null", "None", "N/A", "No suggestions.", "No changes needed.", "Nothing to improve.", "-"])
def test_p5_17_no_suggestion_is_shown_when_the_model_has_none(client, fake, suggestion):
    fake.result = model_json(evaluation={"clarity": 9, "professionalism": 9, "personalization": None, "suggestion": suggestion})
    evaluation = client.post("/api/generate", json={"mode": "grammar", "input": "x"}).json()["evaluation"]
    assert evaluation["suggestion"] is None and evaluation["clarity"] == 9


def test_p5_17_a_real_suggestion_is_kept_and_the_prompt_allows_none(client, fake):
    fake.result = model_json(evaluation={"clarity": 9, "professionalism": 9, "personalization": None, "suggestion": "Name the deadline in the first sentence."})
    assert client.post("/api/generate", json={"mode": "grammar", "input": "x"}).json()["evaluation"]["suggestion"] == "Name the deadline in the first sentence."
    prompt = fake.calls[-1]["input"]
    assert "or null when there is nothing worth changing" in prompt and "Never tell the user to send, review or use the text" in prompt
    assert '"suggestion": "<one specific, actionable improvement, or null>"' in prompt


REQUEST = httpx2.Request("POST", "https://api.openai.com/v1/responses")


def provider_error(cls, status, code=None):
    body = {"message": "SECRET upstream text sk-proj-abc123", "type": "invalid_request_error", "code": code}
    return cls("SECRET upstream text sk-proj-abc123", response=httpx2.Response(status, request=REQUEST), body=body)


@pytest.mark.parametrize("error, status, message", [
    (provider_error(openai.BadRequestError, 400, "invalid_prompt"), 422, server.DECLINED_BY_PROVIDER),         # the live W5-04 refusal
    (provider_error(openai.BadRequestError, 400, "content_policy_violation"), 422, server.DECLINED_BY_PROVIDER),
    (provider_error(openai.BadRequestError, 400, "context_length_exceeded"), 422, server.TOO_LONG_FOR_PROVIDER),
    (provider_error(openai.BadRequestError, 400, "unknown_parameter"), 502, server.NOT_PROCESSED),             # invalid request
    (provider_error(openai.RateLimitError, 429), 429, server.RATE_LIMITED),
    (provider_error(openai.InternalServerError, 503), 502, server.TEMPORARY_PROBLEM),
    (openai.APITimeoutError(request=REQUEST), 504, server.TIMED_OUT),
    (openai.APIConnectionError(request=REQUEST), 503, server.NOT_REACHED),
])
def test_p5_14_each_kind_of_provider_failure_has_its_own_safe_message(client, fake, error, status, message):
    fake.result = error
    response = client.post("/api/generate", json={"mode": "grammar", "input": "The reports was sent."})
    assert (response.status_code, response.json()) == (status, {"detail": message})
    assert "SECRET" not in response.text and "sk-" not in response.text and "invalid_prompt" not in response.text
    assert len(fake.calls) == 1  # one request: a refused or failed request is not sent again by the application


def test_p5_14_the_messages_are_distinct_and_claim_no_reason():
    messages = [server.RATE_LIMITED, server.DECLINED_BY_PROVIDER, server.TOO_LONG_FOR_PROVIDER, server.NOT_PROCESSED,
                server.TEMPORARY_PROBLEM, server.TIMED_OUT, server.NOT_REACHED]
    assert len(set(messages)) == len(messages)
    assert "does not say which part" in server.DECLINED_BY_PROVIDER and "sometimes by mistake" in server.DECLINED_BY_PROVIDER
    assert not any(word in server.DECLINED_BY_PROVIDER.lower() for word in ("violat", "harmful", "inappropriate", "unsafe", "policy"))
    assert all("Your text has not been changed" in m for m in messages if m != server.RATE_LIMITED)


def test_p5_14_a_refusal_by_the_filter_reads_the_same_whether_it_comes_before_or_after_generation(client, fake):
    fake.result = FakeResult("", status="incomplete", reason="content_filter")
    assert client.post("/api/generate", json={"mode": "grammar", "input": "x"}).json() == {"detail": server.DECLINED_BY_PROVIDER}


# ---------- Found by the independent review of 20 Dec 2026 ----------

@pytest.mark.parametrize("text", ["We sold 1.2.3 million units and did not pay 5.", "Reference " + "7" * 12000 + " is not valid.", "", "   ", "नमस्ते, कल मत आना।"])
def test_odd_input_does_not_stop_the_rules(text):
    """"1.2.3 million" and a figure of 12,000 digits raised, and with that every finding for the text was lost."""
    assert isinstance(wi.findings({"mode": "rewrite", "input": text}, "We sold many units and paid 5."), list)


def test_a_lost_not_is_still_found_beside_a_thing_that_is_no_figure():
    found = wi.findings({"mode": "rewrite", "input": "We sold 1.2.3 million units and did not pay 5."}, "We sold 1.2.3 million units and paid 5.")
    assert "negation" in {f["kind"] for f in found}


def test_a_text_without_full_stops_is_answered_quickly():
    """12,000 characters in one "sentence" took eight seconds inside the request."""
    import time
    started = time.perf_counter()
    wi.findings({"mode": "rewrite", "input": "a" * 12000}, "Hello.")
    wi.findings({"mode": "rewrite", "input": ("we will send the report on friday and " * 400)[:12000]}, ("we will send the report on friday and " * 400)[:12000])
    assert time.perf_counter() - started < 3


@pytest.mark.parametrize("source, output", [
    ("Call me at 15:30.", "Call me at 3:30 pm."),
    ("See note [3] for the figures.", "See note [3] for the numbers."),
    ("Can you send me the file?", "Could you send me the file? I will be grateful!"),
])
def test_a_faithful_rewrite_of_these_kinds_gets_no_finding(source, output):
    assert wi.findings({"mode": "rewrite", "input": source}, output) == []


# ---------- Found by the second independent review of 20 Dec 2026 (after the repairs of the first) ----------

@pytest.mark.parametrize("added", [
    "We will be glad to refund you in full.", "I will be delighted to cover the costs.", "I will be happy to send it.",
    "We will be thankful for your patience and will refund you on Monday.",
])
def test_a_promise_behind_a_friendly_word_is_still_a_promise(added):
    source = "The parcel arrived damaged and the customer is upset."
    assert "commitment" in kinds(wi.findings({"mode": "rewrite", "input": source}, f"{source} {added}"))


@pytest.mark.parametrize("added", ["I will be grateful if you reply.", "I will be sorry to see you go.", "We will be open as usual."])
def test_a_feeling_or_a_state_is_still_no_promise(added):
    source = "The parcel arrived damaged and the customer is upset."
    assert "commitment" not in kinds(wi.findings({"mode": "rewrite", "input": source}, f"{source} {added}"))


@pytest.mark.parametrize("length", [1000, 1400, 1490, 1520, 1600, 2000, 6000])
def test_a_promise_at_the_end_of_a_very_long_sentence_is_found(length):
    """Over 1,500 characters the sentence was not asked about promises at all; under it, the words in front hid one."""
    filler = ", ".join(f"the {w} point stands" for w in "first second third fourth fifth sixth seventh eighth ninth tenth".split() * 30)
    source = "Here are the points: " + filler + "."
    output = ("Here are the points: " + filler)[:length] + " and we will refund you in full and pay compensation."
    assert "commitment" in kinds(wi.findings({"mode": "rewrite", "input": source}, output))


def test_a_long_sentence_without_a_break_still_does_not_hold_up_the_request():
    import time
    words = "if unless when not never will shall and or but the a parcel order refund Monday 12,000 "
    text = (words * 800)[:12000]
    start = time.perf_counter()
    wi.findings({"mode": "rewrite", "input": text}, text + " extra")
    wi.findings({"mode": "rewrite", "input": "short"}, text)
    assert time.perf_counter() - start < 6


@pytest.mark.parametrize("source, output, found", [
    ("The call is at 15:30.", "The call is at 3:30 pm.", False),
    ("The call is at 15:30.", "The call is at 3:30 am.", True),
    ("The call is at 13:00.", "The call is at 1 am.", True),
    ("The call is at 3 pm.", "The call is at 3 am.", True),
    ("The call is at 9:15 am.", "The call is at 9:15 pm.", True),
    ("The call is at 3 pm.", "The call is at 15:00.", False),
    ("The call is at 23:15.", "The call is at 11:15 pm.", False),
    ("The call is at 15:30.", "The call is at 3:30.", False),     # the half of the day is not said: no confirmed difference
    ("Calls are at 3 am and 3 pm.", "Calls are at 3 pm and 3 am.", False),
])
def test_the_same_hour_in_the_other_half_of_the_day_is_a_changed_time(source, output, found):
    messages = [f["message"] for f in wi.findings({"mode": "rewrite", "input": source}, output)]
    assert any("time of day" in m for m in messages) is found


def test_known_limit_a_bare_hour_turned_into_the_evening_is_not_seen():
    """Open: "9:00" may be either half of the day, so "21:00" is no confirmed difference, and the figures are equal."""
    assert wi.findings({"mode": "rewrite", "input": "The call is at 9:00."}, "The call is at 21:00.") == []


@pytest.mark.parametrize("blank, is_one", [("[ ]", True), ("[___]", True), ("[name]", True), ("[3 items]", True),
                                           ("[3]", False), ("[2, 5]", False), ("[1-3]", False),
                                           ("[^1]", False), ("[12:30]", False),   # a footnote, a time stamp
                                           ("[...]", True)])                      # "Dear [...]," that the user did not write
def test_an_empty_blank_is_a_placeholder_and_a_reference_number_is_not(blank, is_one):
    found = kinds(wi.findings({"mode": "rewrite", "input": "Thank you for the report."}, f"Thank you for the report {blank}."))
    assert ("placeholder" in found) is is_one


# ---------- Found by the third independent check of 20 Dec 2026 (after the repairs of the second) ----------

def test_an_offer_of_help_is_courtesy_and_an_offer_of_money_is_not():
    source = "Thank you for the report."
    assert "commitment" not in kinds(wi.findings({"mode": "rewrite", "input": source}, source + " We will be happy to assist you further."))
    assert "commitment" in kinds(wi.findings({"mode": "rewrite", "input": source}, source + " We will be happy to refund you."))


def test_known_limit_promises_are_counted_not_compared():
    """Open, and older than this repair: the result may make as many promises as the source without a finding, whatever
    they are. A long source sentence is read now, so its promises count too."""
    source = "we will look into the delay and we will call you back " + "and the parcel is with the depot " * 60
    output = "We will refund the delivery charge in full. We will replace the two scratched chairs free of charge."
    assert "commitment" not in kinds(wi.findings({"mode": "rewrite", "input": source}, output))


# ---------- Found by the fourth independent check of 20 Dec 2026 (after the repairs of the third) ----------

def test_a_courtesy_beside_a_promise_does_not_hide_the_promise():
    source = "The unit arrived broken."
    out = source + " We will be pleased to assist and will replace the unit free of charge."
    assert "commitment" in kinds(wi.findings({"mode": "rewrite", "input": source}, out))
    assert "commitment" not in kinds(wi.findings({"mode": "rewrite", "input": source}, source + " We will be pleased to assist."))
