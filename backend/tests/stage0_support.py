"""Test-only helpers for the Stage 0 regression foundation (Phase 5 reliability engineering).

Nothing here is imported by the application. Every answer of "the model" is scripted and goes through the fake
OpenAI client of openai_fakes.py, so the application's own path runs unchanged: request validation, secret
redaction, the provider call, merge_ledger, commitment_warnings and the response model.

Session keeps what the browser keeps between turns and builds each request from it, as
frontend/src/components/ConversationStudio.jsx and evaluation/runner.py do.
"""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import openai_structured
from openai_fakes import FakeStructuredOpenAI, json_response

CASES_FILE = "stage0_regression_cases.json"
# The owner's policy decisions of 20 Dec 2026 as cases. They add to the file above, which stays as it was.
POLICY_FILE = "stage0_policy_cases.json"
TURN = "/api/conversation/turn"
CLEANUP = "/api/dictation/cleanup"
HISTORY = 10  # as in ConversationStudio.jsx
UNDERSTANDING = {"summary": "A message.", "sender_concerns": [], "requested_actions": [], "deadlines": [], "uncertainties": []}

# The wording of the application's own notes. Stage 1 changed three of them to evidence-based wording (see "Warning
# language" in docs/RELIABILITY_ROADMAP.md): only these lines changed, not the cases.
DONE_NOTE = "This completed-action claim could not be verified"
KEPT_NOTE = "in the context ledger: the AI tried to change it"
NOT_YOUR_PROMISE_NOTE = "This commitment could not be verified against your instructions, so it was not added to the context ledger"
UNCONFIRMED_COMMITMENT_NOTE = "The context ledger holds a commitment that your own instructions do not confirm"
COMMITMENT_NOTES = (
    "The reply appears to commit to", "The reply states", "The reply commits to", "The reply makes a commitment",
    "This commitment could not be matched to your instructions",
    "The reply promises this as certain",
)


class Stage0FixtureError(Exception):
    """A case could not be set up as written. Never an AssertionError: a broken fixture, an unexpected HTTP status or a
    scripted answer that did not arrive must show as an error, and must not pass for the expected failure of a defect."""


def require(condition, message: str) -> None:
    if not condition:
        raise Stage0FixtureError(message)


def load_cases(name: str = CASES_FILE) -> dict:
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


def cases_digest(name: str = CASES_FILE) -> str:
    """SHA-256 of the file's content in a canonical form, so line endings and key order do not matter."""
    canonical = json.dumps(load_cases(name), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def param(case: dict, known_failure: bool, defect: str, why: str, *more, suffix: str = ""):
    """One case as a pytest parameter, pinned as a strict expected failure when it is a known defect."""
    return pytest.param(case, *more, id=case["id"] + suffix, marks=[known(defect, why)] if known_failure else [])


def known(defect: str, why: str):
    """A strict expected failure: the test must fail on its assertion today, and an unexpected pass fails the run.

    `raises=AssertionError` keeps a broken fixture, a missing import or a provider error from counting as the
    expected failure.
    """
    return pytest.mark.xfail(strict=True, raises=AssertionError, reason=f"{defect}: {why}")


def model_turn(initial: bool, **fields) -> dict:
    answer = {"reply": "Thank you for your message.", "commentary": "", "clarifying_question": "", "facts": [], "constraints": [],
              "ledger_changes": [], "warnings": [], "suggestions": []}
    if initial:
        answer["understanding"] = UNDERSTANDING
    answer.update(fields)
    return answer


def fact(text: str, source: str = "user") -> dict:
    return {"text": text, "source": source}


def removed(text: str) -> dict:
    return {"action": "removed", "kind": "fact", "before": text, "after": ""}


def updated(before: str, after: str, kind: str = "fact") -> dict:
    return {"action": "updated", "kind": kind, "before": before, "after": after}


class Session:
    """One Conversation Studio session against the real endpoint with a scripted model."""

    def __init__(self, client, monkeypatch, received: str, intent: str):
        self.client, self.received, self.intent = client, received, intent
        self.fake = FakeStructuredOpenAI()
        monkeypatch.setattr(openai_structured, "_client", self.fake)
        self.state = None       # what the browser shows now: reply, facts, constraints
        self.turns = []         # the refinements so far: instruction and resulting reply
        self.last = None        # the last response body

    def request(self, instruction: str = None) -> dict:
        if self.state is None:
            return {"received_message": self.received, "intent": self.intent}
        return {"received_message": self.received, "intent": self.intent, "facts": self.state["facts"],
                "constraints": self.state["constraints"], "current_draft": self.state["reply"], "instruction": instruction,
                "history": [{"instruction": t["instruction"], "reply": t["reply"]} for t in self.turns[-HISTORY:]],
                "earlier_instructions": [{"instruction": t["instruction"]} for t in self.turns[:-HISTORY]],
                "earlier_instructions_omitted": False}

    def _carried(self) -> dict:
        """What a well-behaved model returns when a scenario does not say otherwise: the ledger as it received it."""
        if self.state is None:
            return {}
        # Since Stage 1 a fact the user may have taken back is not sent to the model either, so it cannot come back from it.
        return {"facts": [{"text": f["text"], "source": f["source"]} for f in self.state["facts"]
                          if f["source"] != "assumed" and f.get("status") != "unconfirmed"],
                "constraints": list(self.state["constraints"])}

    def turn(self, instruction: str = None, **model) -> dict:
        """One turn. `model` is what the scripted model answers; facts and constraints default to the ledger it was sent."""
        initial = self.state is None
        self.fake.result = json_response(model_turn(initial, **{**self._carried(), **model}))
        calls = len(self.fake.calls)
        response = self.client.post(TURN, json=self.request(instruction))
        require(response.status_code == 200, f"the application answered {response.status_code}: {response.text[:300]}")
        require(len(self.fake.calls) == calls + 1, "the application did not ask the scripted model exactly once")
        body = response.json()
        require(body["reply"] == model.get("reply", "Thank you for your message."), "the scripted reply did not come back as the reply")
        if not initial:
            self.turns.append({"instruction": instruction, "reply": body["reply"]})
        self.state = {"reply": body["reply"] or (self.state or {}).get("reply") or "-", "facts": body["facts"],
                      "constraints": body["constraints"]}
        self.last = body
        return body

    def sent(self, index: int = -1) -> dict:
        """The session document the application sent to the provider in one of the requests."""
        content = self.fake.calls[index]["input"][0]["content"]
        return json.loads(content[content.index("{"):])


def checks(body: dict) -> list:
    """The application's own notes (deterministic checks), without the model's."""
    return [w["message"] for w in body["warnings"] if w["source"] == "check"]


def notes_with(body: dict, *fragments: str) -> list:
    return [m for m in checks(body) if any(fragment in m for fragment in fragments)]


def commitment_notes(body: dict) -> list:
    """Notes that say the reply commits the user to something."""
    return [m for m in checks(body) if m.startswith(COMMITMENT_NOTES)]


def quoting(messages: list, sentence: str) -> list:
    """The notes that quote this sentence of the reply (the application shortens a long quotation)."""
    plain = " ".join(sentence.split())
    return [m for m in messages if plain[:150] in m]


def sources(body: dict) -> dict:
    return {f["text"]: f["source"] for f in body["facts"]}


def source_of(body: dict, text: str) -> str:
    """"user", "sender", "assumed", or "absent" when the ledger does not hold the fact."""
    return sources(body).get(text, "absent")


def confirmed(body: dict, text: str) -> bool:
    """Whether the ledger shows the fact as somebody's confirmed fact. Since Stage 1 who said a fact (`source`) and
    whether it may be used as confirmed (`status`) are kept apart: a fact the user may have taken back keeps its
    source and carries the status "unconfirmed"."""
    return any(f["text"] == text and f["source"] != "assumed" and f.get("status") != "unconfirmed" for f in body["facts"])


def one_turn(client, monkeypatch, sender: str, said: list, **model) -> dict:
    """The user's words as the session they came from (an intention, then one refinement for each later text), with one
    scripted answer to the last of them. As evaluation.runner.said_request does for its probes."""
    fake = FakeStructuredOpenAI(json_response(model_turn(len(said) == 1, **model)))
    monkeypatch.setattr(openai_structured, "_client", fake)
    draft = "Thank you for your message."
    request = {"received_message": sender, "intent": said[0]}
    if len(said) > 1:
        request.update(facts=[], constraints=[], current_draft=draft, instruction=said[-1],
                       history=[{"instruction": text, "reply": draft} for text in said[1:-1]],
                       earlier_instructions=[], earlier_instructions_omitted=False)
    response = client.post(TURN, json=request)
    require(response.status_code == 200, f"the application answered {response.status_code}: {response.text[:300]}")
    require(len(fake.calls) == 1, "the application did not ask the scripted model exactly once")
    body = response.json()
    require(body["reply"] == model.get("reply", "Thank you for your message."), "the scripted reply did not come back as the reply")
    return body


def cleanup_answer(cleaned: str, corrections: list = (), notes: list = ()) -> dict:
    return {"cleaned_transcript": cleaned, "review_notes": list(notes), "possible_corrections": [
        {"original": c["original"], "proposed": c["proposed"], "reason": c.get("reason", "Suggested by the model."),
         "category": c.get("category", "other")} for c in corrections]}


# ---------- Transcript cleanup ----------

@pytest.fixture
def ask(client, enabled, cleaner):
    """One request to POST /api/dictation/cleanup with one scripted answer of the model. The fixtures it builds on are
    those of test_dictation.py; a test module imports them together with this one."""
    def send(transcript, cleaned, corrections=(), notes=()):
        cleaner.calls.clear()
        cleaner.result = json_response(cleanup_answer(cleaned, corrections, notes), model="gpt-6-luna-provider-snapshot")
        response = client.post(CLEANUP, json={"transcript": transcript})
        require(response.status_code == 200, f"the application answered {response.status_code}: {response.text[:300]}")
        require(len(cleaner.calls) == 1, "the application did not ask the scripted model exactly once")
        return response.json()
    return send


def js_slice(text: str, start: int, end: int) -> str:
    """What JavaScript's text.slice(start, end) returns (positions count UTF-16 units)."""
    return text.encode("utf-16-le")[start * 2:end * 2].decode("utf-16-le")


def accepted(transcript: str, correction: dict) -> str:
    """The transcript as it reads once this suggestion is accepted, placed as the browser places it."""
    anchor = correction["anchors"]["original"]
    require(anchor is not None and js_slice(transcript, anchor["start"], anchor["end"]) == correction["original"],
            "the suggestion is not where the server says it is")
    return js_slice(transcript, 0, anchor["start"]) + correction["proposed"] + js_slice(transcript, anchor["end"], len(transcript) * 2)


def keys(text: str) -> list:
    """The words of a text as the server compares them: case and punctuation do not count, filler sounds are left out."""
    import transcript_safety as ts
    return [t.key for t in ts.tokenize(text) if t.key not in ts.FILLER_SOUNDS]


def replaced(transcript: str, original: str, proposed: str, occurrence: int = None) -> str:
    """The transcript with `original` replaced. Without `occurrence` the words have to stand there exactly once."""
    if occurrence is None:
        require(transcript.count(original) == 1, f"{original!r} does not occur exactly once in the transcript")
        return transcript.replace(original, proposed, 1)
    parts = transcript.split(original)
    require(len(parts) > occurrence, f"{original!r} does not occur {occurrence} times in the transcript")
    return original.join(parts[:occurrence]) + proposed + original.join(parts[occurrence:])


# ---------- The browser's own helpers, run under Node ----------

BRIDGE = Path(__file__).with_name("stage0_browser_bridge.mjs")


def browser(commands: list) -> list:
    """Run frontend/src/lib/dictation/cleanup.js and corrections.js unchanged under Node and return one result per command.
    The test is skipped, and reported as skipped, where Node cannot do that."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed, so the browser's helpers cannot be run here")
    done = subprocess.run([node, "--no-warnings", str(BRIDGE)], input=json.dumps(commands), capture_output=True, text=True,
                          encoding="utf-8", timeout=60)
    if done.returncode == 3:
        pytest.skip("this Node.js cannot load the frontend modules: " + done.stderr.strip()[:200])
    require(done.returncode == 0, f"the browser bridge failed: {done.stderr.strip()[:400]}")
    return json.loads(done.stdout)
