# Resolved Stage 0 expected failures

The Stage 0 fixtures (`stage0_regression_cases.json`, `stage0_policy_cases.json`) are frozen by digest and keep their
historical `known_failure` labels: they say what was broken at `6553d1c`. When a repair stage makes one of those
assertions pass, the test is listed here, in the file of the stage that repaired it, with the defect it belonged to.
`conftest.py` then removes the strict expected-failure marker, so the test is an ordinary test from then on: it fails
the run if the repair is ever lost.

Rules:

- An entry is added only after the test passed with its original assertion, for the reason the repair intended. One exception,
  made by the owner's decision on provenance and confirmation: the six unclear-withdrawal entries of Stage 1 (S0-PD-AM-01) pass an
  assertion that asks "not confirmed, and still the user's by source" where it first asked `source != "user"`.
- An entry that names a test which does not exist, or which carries no expected-failure marker, fails the collection.
- Nothing here changes a fixture, a label or an assertion. Where the approved policy changed an assertion, the change
  is in the test file itself and is explained in `docs/phase-5-evaluation/stages-1-6a-implementation.md`.

Form: `{"stage": "1", "resolved": {"<test file>::<test>[<case>]": "<defect>"}}`.

## Advisory plan notes (20 Dec 2026)

`advisory.json` lists the Stage 0 reply cases that expect `silent` and now carry the advisory plan note. For them two
things are counted apart, as the owner decided:

- **The original assertion** (no note that the commitment is not the user's) is met. Their entries in `stage3.json` stay.
- **Silence** is not met. `test_stage0_quiet_replies.py` holds that requirement as a strict expected failure per case.

One of the eleven, S0-07-02, was quiet at `6553d1c` because no commitment was seen in the reply at all.

## Open again

The reply check of S0-07-04 was removed from `stage3.json` on 20 Dec 2026: sending is not arriving. The fixture keeps its
expectation; the corrected policy is in `test_policy_sending_is_not_arriving.py`.
