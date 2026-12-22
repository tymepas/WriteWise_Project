import os
import sys
from pathlib import Path

# Mocked tests must never use a real key. Set a fake one before server.py loads
# backend/.env (python-dotenv does not override variables that already exist).
os.environ["OPENAI_API_KEY"] = "test-key-not-real"
# Every OpenAI client (Writing, Conversation, transcription, cleanup) reads this base URL. It points
# at a closed local port, so even a client that was built by mistake could not reach the paid API.
os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:9"
os.environ["OPENAI_CONVERSATION_MODEL"] = "gpt-6.1-terra"
os.environ["OPENAI_CONVERSATION_REASONING_EFFORT"] = ""
os.environ["OPENAI_DICTATION_CLEANUP_MODEL"] = "gpt-6-luna"
os.environ["CONVERSATION_STUDIO_MOCK"] = "0"
# Pre-migration settings: set empty so a developer's backend/.env cannot fill them in.
for _name in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ANTHROPIC_EFFORT", "ANTHROPIC_BASE_URL",
              "ANTHROPIC_AUTH_TOKEN", "DICTATION_CLEANUP_MODEL"):
    os.environ[_name] = ""
# Smart Dictation: off unless a test switches it on.
os.environ["DICTATION_ENABLED"] = "0"
os.environ["DICTATION_MOCK"] = "0"
os.environ["DICTATION_CLEANUP_ENABLED"] = "0"
os.environ["DICTATION_ALLOW_REMOTE"] = "0"
os.environ["OPENAI_TRANSCRIPTION_MODEL"] = "gpt-transcribe"
# Set (not removed), because server.py's load_dotenv fills in any variable that is missing, so a
# value in a developer's backend/.env could otherwise leak into the tests.
os.environ["DICTATION_MAX_TRANSCRIPTIONS"] = ""
os.environ["DICTATION_MAX_CLEANUPS"] = ""
os.environ["VERCEL"] = ""
# Usage limits, the shared store and the database-free settings (Phase 7): empty, so that a developer's backend/.env
# can neither limit the tests nor change which key or mode they run with.
for _name in ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN", "KV_REST_API_URL", "KV_REST_API_TOKEN", "WRITEWISE_DEPLOYED",
              "GUARD_PER_MINUTE", "GUARD_PER_DAY_PER_CLIENT", "GUARD_CONCURRENT", "GUARD_CONCURRENT_PER_CLIENT", "GUARD_DAILY_WRITING",
              "GUARD_DAILY_CONVERSATION", "GUARD_DAILY_TRANSCRIPTION", "GUARD_DAILY_CLEANUP", "GUARD_REQUIRE_FOR_WRITING",
              "GUARD_PLATFORM_CONTROLS", "OPENAI_CONVERSATION_API_KEY", "OPENAI_DICTATION_API_KEY"):
    os.environ[_name] = ""

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# Shared test data such as prompt_mode_cases.py, also used by the live tests.
sys.path.insert(0, str(Path(__file__).resolve().parent))


# ---------- Stage 0 expected failures that a later stage repaired ----------
#
# The frozen fixtures keep their historical known_failure labels. A test listed in stage0_resolved/*.json has been
# repaired: its strict expected-failure marker is removed here, so it is an ordinary test again.
import json  # noqa: E402

import pytest  # noqa: E402

_RESOLVED_DIR = Path(__file__).resolve().parent / "stage0_resolved"


def resolved_stage0_tests() -> dict:
    """Test id (file::test[case]) to (stage, defect), from every stage file."""
    found = {}
    for path in sorted(_RESOLVED_DIR.glob("stage*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for test, defect in data["resolved"].items():
            if test in found:
                raise pytest.UsageError(f"{test} is listed as resolved twice ({found[test][0]} and {data['stage']})")
            found[test] = (str(data["stage"]), defect)
    return found


def pytest_collection_modifyitems(config, items):
    resolved = resolved_stage0_tests()
    if not resolved:
        return
    seen, files = set(), set()
    for item in items:
        key = item.nodeid.replace("\\", "/").split("tests/")[-1]
        files.add(key.split("::")[0])
        if key not in resolved:
            continue
        seen.add(key)
        if not any(mark.name == "xfail" for mark in item.own_markers):
            raise pytest.UsageError(f"{key} is listed as resolved but carries no expected-failure marker")
        item.own_markers[:] = [mark for mark in item.own_markers if mark.name != "xfail"]
    # A listed test that does not exist is an error, unless this run selected only part of the tests.
    partial = (any("::" in str(arg) for arg in config.args) or config.getoption("keyword", "") or config.getoption("markexpr", "")
               or config.getoption("deselect", None) or config.getoption("lf", False) or config.getoption("failedfirst", False))
    stale = sorted(key for key in resolved if key not in seen and key.split("::")[0] in files)
    if stale and not partial:
        raise pytest.UsageError("listed as resolved but not found: " + ", ".join(stale[:5]))
