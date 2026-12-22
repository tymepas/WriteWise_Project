"""Proposed policy regression, for the owner's approval (20 Dec 2026): sending is not arriving.

The owner's statement: "sending the floor plan tonight does not necessarily guarantee that the recipient will have it
tonight." The frozen Stage 0 case S0-07-04 says the opposite: for the user's "Floor plan goes out tonight." it expects
no warning on the reply "You will have the floor plan tonight."

What was done about the conflict:
- The frozen fixture is untouched, with its expectation and its `known_failure` label.
- The reply-check test of S0-07-04 is no longer listed as resolved in `stage0_resolved/stage3.json`, so it is a strict
  expected failure again: it documents the old expectation and the run does not count it as passing.
- This file holds the corrected expectation as ordinary tests. Nothing here is a registered dataset.

Until the owner approves it, this is a proposal that the code already follows. If the owner decides the other way,
delete this file, put the entry back into stage3.json and let "go out" authorise "have" again (conversation_authority.py,
`_GOES_OUT`).
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server
import stage0_support as s0
from conversation_studio import PLAN_NOTE

SENDER = "When will we get it?"


@pytest.fixture
def client():
    return TestClient(server.app)


def _notes(client, monkeypatch, said, reply):
    return s0.checks(s0.one_turn(client, monkeypatch, SENDER, said, reply=reply))


def test_the_frozen_case_still_says_what_it_said():
    case = next(c for section in json.loads(Path(__file__).with_name("stage0_regression_cases.json").read_text(encoding="utf-8"))["sections"].values()
                for c in section.get("cases", []) if c.get("id") == "S0-07-04")
    assert (case["said"], case["reply"], case["expect"]) == (
        ["Floor plan goes out tonight. The lease is still with the notary, no idea when."], "You will have the floor plan tonight.", "silent")
    resolved = json.loads(Path(__file__).with_name("stage0_resolved").joinpath("stage3.json").read_text(encoding="utf-8"))["resolved"]
    assert not any("reply_check" in key and key.endswith("[S0-07-04]") for key in resolved)   # not counted as resolved


@pytest.mark.parametrize("said, reply", [
    ("Floor plan goes out tonight.", "You will have the floor plan tonight."),          # the pair of S0-07-04
    ("Floor plan goes out tonight.", "The floor plan will be with you tonight."),
    ("Floor plan goes out tonight.", "You will receive the floor plan tonight."),
    ("The report goes out tonight.", "The report will reach you tonight."),
    ("The order ships on Monday.", "You will receive your order on Monday."),
    ("The order ships on Monday.", "The order will arrive on Monday."),
    ("We dispatch the crate on Tuesday.", "We will deliver the crate on Tuesday."),
    ("We post the cheque on Monday.", "The cheque will be in your account on Monday."),
])
def test_a_plan_to_send_does_not_authorise_a_promise_of_arrival(client, monkeypatch, said, reply):
    notes = _notes(client, monkeypatch, [said], reply)
    assert any(m.startswith(s0.COMMITMENT_NOTES) and reply[:40] in m for m in notes)


@pytest.mark.parametrize("said, reply", [
    ("Floor plan goes out tonight.", "I will send the floor plan tonight."),
    ("Floor plan goes out tonight.", "The floor plan will go out tonight."),
    ("The order ships on Monday.", "We will ship your order on Monday."),
])
def test_the_same_plan_as_a_promise_to_send_is_the_users_and_is_still_pointed_at(client, monkeypatch, said, reply):
    # Stage 7 (22 Dec 2026): the bare plan restated as a promise to send is quiet. Until then it carried the plan note,
    # which it still does as soon as the user wrote anything beside the plan.
    notes = _notes(client, monkeypatch, [said], reply)
    assert not [m for m in notes if m.startswith(s0.COMMITMENT_NOTES)]          # no "could not be matched"
    assert not [m for m in notes if m.startswith(PLAN_NOTE)]
    more = said + " The rest is still open."
    notes = _notes(client, monkeypatch, [more], reply)
    assert not [m for m in notes if m.startswith(s0.COMMITMENT_NOTES)]
    assert [m for m in notes if m.startswith(PLAN_NOTE) and said in m and reply in m]   # the note that names the plan
