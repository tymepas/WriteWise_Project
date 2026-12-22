# Evidence files read by the tests

These files are test data only. They are recorded, synthetic evaluation material that some backend and
frontend tests replay offline. No test calls an AI service, and nothing here is used by the application.

They were copied one by one, byte for byte, from the WriteWise Companion repository
(`tymepas/WriteWise_Companion`, commit `418fb601a58482f7a02c8427bfa9e004f028589c`), where they live at the
same relative path without the `backend/tests/evidence/` prefix:

| File | Read by |
|---|---|
| `docs/openai-migration-evaluation/phase-3-6-results-2026-12-16.json` | `test_conversation_phase4.py` |
| `docs/phase-4-evaluation/phase-4-results-2026-12-16.json` | `test_conversation_phase4.py`, `frontend/src/lib/conversation/notes.test.js` |
| `docs/phase-4-evaluation/scenarios-v1.json` | `test_conversation_phase4.py` |
| `docs/phase-4-evaluation/integrated-results-2026-12-16.json` | `test_conversation_reliability.py` |
| `docs/dictation-evaluation/phase-4c-cleanup-dataset-v1.json` | `test_transcript_safety.py`, `test_stage0_cleanup.py`, `test_stage0_fixtures.py`, `test_stage2_dictation_policy.py` |
| `docs/dictation-evaluation/phase-4c-results-2026-12-16.json` | `test_transcript_safety.py` |
| `evaluation/datasets/index.json` | `test_stage0_fixtures.py` |
| `evaluation/datasets/cleanup-dev.json` | `test_stage0_cleanup.py`, `test_stage0_fixtures.py`, `test_stage2_dictation_policy.py` |
| `evaluation/datasets/writing-dev.json` | `test_writing_integrity.py`, `test_stage7_writing.py` |

Rules for this folder:

- Historical records: do not edit them. A later difference belongs in a new file.
- The evaluation framework itself, review keys, private validation sets, recordings and local results are
  not part of this repository and must not be added here.
- `index.json` lists dataset paths as they are in the Companion repository; `test_stage0_fixtures.py` maps
  the `docs/` and `evaluation/` entries to this folder.
- The folder is inside `backend/tests/`, which `vercel.json` already keeps out of the deployed function.
