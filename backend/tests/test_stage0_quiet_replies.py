"""The Stage 0 reply cases that expect `silent`, read strictly: nothing about the commitment at all.

The original Stage 0 test (test_p5_07_p5_04_the_reply_check_warns_exactly_when_the_user_gave_no_permission) asks that no
note says the commitment is not the user's. That assertion is unchanged and is what `stage0_resolved/stage3.json`
records. Since the conservative fallback of 20 Dec 2026 a reply whose only permission is a plan in the present tense
carries an advisory plan note. Such a reply is not refused, and it is not quiet either.

This file keeps the stricter reading visible: quiet means neither a warning nor a plan note. The cases listed in
`stage0_resolved/advisory.json` are strict expected failures here. They are unresolved as to silence, by the owner's
accounting rule of 20 Dec 2026, and nothing in the frozen fixture was changed for it. S0-07-04 is left out: it is an
open expected failure of the original test (sending is not arriving).
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import server
import stage0_support as s0
from conversation_studio import PLAN_NOTE

HERE = Path(__file__).resolve().parent
CASES = [case for case in s0.load_cases()["sections"]["p5_07_p5_04"]["cases"] if case["expect"] == "silent" and case["id"] != "S0-07-04"]
ADVISORY = json.loads((HERE / "stage0_resolved" / "advisory.json").read_text(encoding="utf-8"))["cases"]


@pytest.fixture
def client():
    return TestClient(server.app)


def _param(case):
    marks = [pytest.mark.xfail(strict=True, reason=f"advisory plan note: not quiet (at 6553d1c: {ADVISORY[case['id']]['at_6553d1c']})")] \
        if case["id"] in ADVISORY else []
    return pytest.param(case, id=case["id"], marks=marks)


@pytest.mark.parametrize("case", [_param(case) for case in CASES])
def test_a_reply_the_user_permitted_gets_no_note_about_the_commitment_at_all(client, monkeypatch, case):
    body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply=case["reply"])
    assert not s0.commitment_notes(body) and not s0.notes_with(body, PLAN_NOTE)


def test_the_advisory_list_is_exactly_the_cases_that_carry_the_plan_note(client, monkeypatch):
    """No case is on the list without the note, and none carries the note without being on the list."""
    noted = set()
    for case in CASES:
        body = s0.one_turn(client, monkeypatch, case["sender"], case["said"], reply=case["reply"])
        assert not s0.commitment_notes(body), case["id"]      # the original assertion holds for every one of them
        if s0.notes_with(body, PLAN_NOTE):
            noted.add(case["id"])
    # Stage 7 (22 Dec 2026): 5, was 11. S0-07-22, 34, 35, 37, 43 and 61 are quiet now and left the advisory list.
    assert noted == set(ADVISORY) and len(ADVISORY) == 5 and len(CASES) == 29
