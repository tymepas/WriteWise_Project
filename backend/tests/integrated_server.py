"""The real application with scripted fake providers, for the browser tests in frontend/e2e-integrated.

Playwright starts this on loopback with an allowlisted environment and disabled dotenv.
Conversation and Dictation use scripted clients. Writing generation is not exercised.

POST /test/script {"transcript", "cleanup", "turns": [...], "dictation": true|false} starts a scenario;
GET /test/calls returns what the application sent to its providers.
"""
import json
import os
import sys
from pathlib import Path

port = int(os.environ.get("INTEGRATED_PORT", "8123"))
keep = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ}
os.environ.clear()
os.environ.update(keep, PYTHON_DOTENV_DISABLED="1", OPENAI_BASE_URL="http://127.0.0.1:9")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conftest  # noqa: E402,F401  (environment; must come before the application)

os.environ["DICTATION_ENABLED"] = "1"
os.environ["DICTATION_CLEANUP_ENABLED"] = "1"

import uvicorn  # noqa: E402
from fastapi import Request  # noqa: E402

import dictation  # noqa: E402
import openai_structured  # noqa: E402
import server  # noqa: E402
import transcription_provider  # noqa: E402
from openai_fakes import json_response  # noqa: E402
from test_conversation_studio import model_turn  # noqa: E402

script = {"transcript": "", "cleanup": None, "turns": []}
calls = {"transcribe": 0, "cleanup": [], "turns": []}


class FakeProvider:
    """Answers every structured request from the script. An unscripted request is an error, not a default."""
    responses = property(lambda self: self)
    audio = property(lambda self: self)
    transcriptions = property(lambda self: self)

    def with_options(self, **_):
        return self

    async def close(self):
        pass

    async def create(self, **kwargs):
        if "file" in kwargs:
            calls["transcribe"] += 1
            return type("Transcription", (), {"text": script["transcript"], "languages": [{"code": "en"}]})()
        name = kwargs["text"]["format"]["name"]
        content = kwargs["input"][0]["content"]
        sent = json.loads(content[content.index("{"):]) if "{" in content else content
        if name.startswith("conversation"):
            calls["turns"].append(sent)
            answer = script["turns"].pop(0)
            result = model_turn(initial=name.endswith("initial"), **answer)
            return result
        calls["cleanup"].append(sent)
        return json_response(script["cleanup"])


@server.app.post("/test/script")
async def set_script(request: Request):
    body = await request.json()
    script.update(transcript=body.get("transcript", ""), cleanup=body.get("cleanup"), turns=list(body.get("turns", [])))
    calls.update(transcribe=0, cleanup=[], turns=[])
    os.environ["DICTATION_ENABLED"] = "1" if body.get("dictation", True) else "0"
    dictation._usage.update(transcriptions=0, cleanups=0)
    return {"ok": True}


@server.app.get("/test/calls")
async def get_calls():
    return calls


if __name__ == "__main__":
    if (os.getenv("OPENAI_BASE_URL") != "http://127.0.0.1:9"
            or os.getenv("OPENAI_API_KEY") != "test-key-not-real"
            or os.getenv("OPENAI_DICTATION_API_KEY") or os.getenv("OPENAI_CONVERSATION_API_KEY")
            or server.usage_guard.store_settings() or server.usage_guard.deployed()):
        raise SystemExit("Unsafe integration settings")
    provider = FakeProvider()
    openai_structured._client = provider
    transcription_provider._client = provider
    uvicorn.run(server.app, host="127.0.0.1", port=port, log_level="warning")
