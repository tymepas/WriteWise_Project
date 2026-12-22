"""Security regression tests (Phase 7). Offline: fake providers, a closed provider address, and for the shared store
a small stand-in that speaks the Redis REST protocol on the loopback address. Nothing here can spend money."""
import asyncio
import json
import logging
import random
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

import audio_samples
import audio_validation
import dictation
import openai_structured
import request_security
import server
import transcription_provider
import usage_guard
import usage_store
from openai_fakes import FakeStructuredOpenAI
from test_conversation_studio import INTENT, RECEIVED, model_turn
from test_dictation import FakeOpenAI as FakeSpeech, cleanup_message

REPO = Path(__file__).resolve().parents[2]
webm = audio_samples.webm_opus            # a countable recording of the given length, as Chrome, Edge and Firefox record it
TURN = {"received_message": RECEIVED, "intent": INTENT}
WRITE = {"mode": "grammar", "input": "their going"}
STORE_TOKEN = "test-store-token-not-real"


class Result:
    status, incomplete_details = "completed", None

    def __init__(self, output="They're going."):
        self.output_text = json.dumps({"output": output, "evaluation": None})


class Writing:
    """Writing Studio's provider client. `hold` makes a request wait, to observe requests that overlap."""

    def __init__(self):
        self.calls, self.result, self.responses, self.hold = [], Result(), self, None

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.hold:
            await self.hold()
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result

    async def close(self):
        pass


@pytest.fixture(autouse=True)
def fresh_counters(monkeypatch):
    monkeypatch.setattr(usage_guard, "_memory", usage_store.MemoryStore())
    monkeypatch.setattr(usage_store, "_cached", None)
    monkeypatch.setattr(dictation, "_usage", {"transcriptions": 0, "cleanups": 0})
    for name in ("GUARD_PER_MINUTE", "GUARD_PER_DAY_PER_CLIENT", "GUARD_CONCURRENT", "GUARD_CONCURRENT_PER_CLIENT", "GUARD_DAILY_WRITING",
                 "GUARD_DAILY_CONVERSATION", "GUARD_DAILY_TRANSCRIPTION", "GUARD_DAILY_CLEANUP", "GUARD_REQUIRE_FOR_WRITING",
                 "UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN", "KV_REST_API_URL", "KV_REST_API_TOKEN", "WRITEWISE_DEPLOYED",
                 "GUARD_PLATFORM_CONTROLS", "OPENAI_CONVERSATION_API_KEY", "OPENAI_DICTATION_API_KEY"):
        monkeypatch.setenv(name, "")


@pytest.fixture
def writing(monkeypatch):
    fake = Writing()
    monkeypatch.setattr(server, "openai_client", fake)
    return fake


@pytest.fixture
def conversation(monkeypatch):
    fake = FakeStructuredOpenAI(model_turn())
    monkeypatch.setattr(openai_structured, "_client", fake)
    return fake


@pytest.fixture
def speech(monkeypatch):
    fake = FakeSpeech()
    monkeypatch.setattr(transcription_provider, "_client", fake)
    return fake


@pytest.fixture
def client():
    return TestClient(server.app)


# ---------- A stand-in for the shared store: the Redis REST protocol on the loopback address ----------

class FakeRedis:
    """Like Redis behind /pipeline: every command is atomic, a pipeline as a whole is not, so the commands of
    different callers interleave (`jitter` forces that)."""

    def __init__(self):
        self.values, self.sets, self.requests, self.fail = {}, {}, [], None
        self.lock, self.jitter = threading.Lock(), False

    def pipeline(self, commands):
        results = []
        for command in commands:
            if self.jitter:
                time.sleep(random.random() / 500)
            with self.lock:
                results.append({"result": self.run(command)})
        return results

    def run(self, command):
        name, args = command[0].upper(), command[1:]
        if name == "SET":
            assert args[2:] == ["EX", args[3], "NX"] and int(args[3]) > 0
            if args[0] in self.values:
                return None
            self.values[args[0]] = int(args[1])
            return "OK"
        if name == "INCR":
            self.values[args[0]] = self.values.get(args[0], 0) + 1
            return self.values[args[0]]
        if name == "ZREMRANGEBYSCORE":
            held = self.sets.setdefault(args[0], {})
            gone = [m for m, score in held.items() if score <= float(args[2])]
            for member in gone:
                del held[member]
            return len(gone)
        if name == "ZADD":
            self.sets.setdefault(args[0], {})[args[2]] = float(args[1])
            return 1
        if name == "ZCARD":
            return len(self.sets.get(args[0], {}))
        if name == "ZREM":
            return int(self.sets.get(args[0], {}).pop(args[1], None) is not None)
        if name == "EXPIRE":
            return 1
        raise AssertionError(f"unexpected command {name}")


@pytest.fixture
def shared_store(monkeypatch):
    redis = FakeRedis()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            redis.requests.append({"path": self.path, "authorization": self.headers.get("Authorization"), "commands": body})
            if self.headers.get("Authorization") != f"Bearer {STORE_TOKEN}":
                status, answer = 401, {"error": "unauthorized"}
            elif redis.fail == "status":
                status, answer = 500, {"error": "down"}
            elif redis.fail == "command":
                status, answer = 200, [{"error": "ERR something"} for _ in body]
            elif redis.fail == "answer lost once":
                redis.fail = None
                redis.pipeline(body)                        # the store did the work; the caller never learns it
                status, answer = 500, {"error": "gateway"}
            else:
                status, answer = 200, redis.pipeline(body)
            data = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", f"http://127.0.0.1:{http.server_address[1]}")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", STORE_TOKEN)
    yield redis
    http.shutdown()
    http.server_close()


@pytest.fixture
def deployed(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")


def ask(method, path, *, peer="203.0.113.7", headers=None, **kwargs):
    """A request through the real application with a chosen TCP peer, as a platform would deliver it."""
    async def send():
        transport = httpx2.ASGITransport(app=server.app, client=(peer, 50000))
        async with httpx2.AsyncClient(transport=transport, base_url="http://writewise.test") as http:
            return await http.request(method, path, headers=headers, **kwargs)
    return asyncio.run(send())


# ---------- 1. Rate limits, daily budgets and concurrency ----------

def test_requests_per_minute_are_limited_across_features_and_a_refused_request_reaches_no_provider(client, writing, conversation, monkeypatch):
    monkeypatch.setenv("GUARD_PER_MINUTE", "2")
    assert client.post("/api/generate", json=WRITE).status_code == 200
    assert client.post("/api/conversation/turn", json=TURN).status_code == 200
    refused = client.post("/api/generate", json=WRITE)
    assert refused.status_code == 429 and refused.json() == {"detail": usage_guard.TOO_MANY}
    assert 1 <= int(refused.headers["retry-after"]) <= 61
    assert client.post("/api/conversation/turn", json=TURN).status_code == 429
    assert len(writing.calls) == 1 and len(conversation.calls) == 1


def test_a_daily_budget_is_per_feature_and_counts_failed_requests_too(client, writing, conversation, monkeypatch):
    monkeypatch.setenv("GUARD_DAILY_WRITING", "2")
    writing.result = RuntimeError("provider failed")
    assert client.post("/api/generate", json=WRITE).status_code == 500      # counted: it may have been billed
    writing.result = Result()
    assert client.post("/api/generate", json=WRITE).status_code == 200
    spent = client.post("/api/generate", json=WRITE)
    assert spent.status_code == 429 and spent.json() == {"detail": usage_guard.BUDGET_SPENT}
    assert len(writing.calls) == 2
    assert client.post("/api/conversation/turn", json=TURN).status_code == 200  # another feature, another budget


def test_a_spent_dictation_budget_tells_the_interface_which_allowance_is_gone(client, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1", "GUARD_DAILY_TRANSCRIPTION": "1"}.items():
        monkeypatch.setenv(name, value)
    upload = lambda: client.post("/api/dictation/transcribe", content=webm(2), headers={"Content-Type": "audio/webm"})
    assert upload().status_code == 200
    spent = upload()
    assert spent.status_code == 429 and spent.json()["limit_reached"] == "transcription"
    assert len(speech.calls) == 1


def test_one_client_cannot_run_two_requests_at_once_and_the_slot_is_free_again_afterwards(writing, monkeypatch):
    monkeypatch.setenv("GUARD_CONCURRENT_PER_CLIENT", "1")

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold():
            started.set()
            await release.wait()
        writing.hold = hold
        transport = httpx2.ASGITransport(app=server.app, client=("203.0.113.7", 50000))
        other = httpx2.ASGITransport(app=server.app, client=("203.0.113.99", 50000))
        async with httpx2.AsyncClient(transport=transport, base_url="http://writewise.test") as http, \
                httpx2.AsyncClient(transport=other, base_url="http://writewise.test") as someone_else:
            first = asyncio.create_task(http.post("/api/generate", json=WRITE))
            await started.wait()
            second = await http.post("/api/generate", json=WRITE)
            writing.hold = None
            neighbour = await someone_else.post("/api/generate", json=WRITE)
            release.set()
            first = await first
            third = await http.post("/api/generate", json=WRITE)
        return first, second, neighbour, third

    first, second, neighbour, third = asyncio.run(scenario())
    assert second.status_code == 429 and second.json() == {"detail": usage_guard.ONE_AT_A_TIME}
    assert (first.status_code, neighbour.status_code, third.status_code) == (200, 200, 200)


def test_the_total_number_of_running_requests_is_limited(writing, monkeypatch):
    monkeypatch.setenv("GUARD_CONCURRENT", "1")

    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold():
            started.set()
            await release.wait()
        writing.hold = hold
        one = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=server.app, client=("203.0.113.7", 1)), base_url="http://writewise.test")
        two = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=server.app, client=("203.0.113.8", 1)), base_url="http://writewise.test")
        async with one, two:
            first = asyncio.create_task(one.post("/api/generate", json=WRITE))
            await started.wait()
            second = await two.post("/api/generate", json=WRITE)
            release.set()
            return await first, second

    first, second = asyncio.run(scenario())
    assert first.status_code == 200 and second.status_code == 429 and second.json() == {"detail": usage_guard.BUSY}


def test_a_request_that_fails_gives_its_slot_back(client, writing, monkeypatch):
    monkeypatch.setenv("GUARD_CONCURRENT_PER_CLIENT", "1")
    writing.result = RuntimeError("provider failed")
    assert client.post("/api/generate", json=WRITE).status_code == 500
    writing.result = Result()
    assert client.post("/api/generate", json=WRITE).status_code == 200


def test_a_limit_that_is_not_a_number_closes_the_endpoints_instead_of_being_ignored(client, writing, conversation, monkeypatch):
    monkeypatch.setenv("GUARD_PER_MINUTE", "ten")
    for path, body in (("/api/generate", WRITE), ("/api/conversation/turn", TURN)):
        refused = client.post(path, json=body)
        assert refused.status_code == 503 and refused.json() == {"detail": usage_guard.UNAVAILABLE}
    assert writing.calls == [] and conversation.calls == []
    assert client.get("/api/conversation/status").json() == {"available": False, "mock": False}


def test_routes_that_spend_nothing_are_never_counted(client, monkeypatch):
    monkeypatch.setenv("GUARD_PER_MINUTE", "1")
    for _ in range(5):
        assert client.get("/api/").status_code == 200
        assert client.get("/api/conversation/status").status_code == 200
        assert client.get("/api/dictation/status").status_code == 200
    assert usage_guard._memory.calls == 0


# ---------- 2. A deployed server fails closed ----------

def test_deployed_without_a_shared_store_the_new_features_are_closed_and_writing_studio_works_as_before(deployed, writing, conversation):
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 503
    assert ask("GET", "/api/conversation/status").json() == {"available": False, "mock": False}
    assert ask("GET", "/api/dictation/status").json()["available"] is False
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200
    assert conversation.calls == [] and len(writing.calls) == 1


def test_deployed_with_a_store_but_no_daily_budget_the_new_features_stay_closed(deployed, shared_store, conversation):
    refused = ask("POST", "/api/conversation/turn", json=TURN)
    assert refused.status_code == 503 and refused.json() == {"detail": usage_guard.UNAVAILABLE}
    assert conversation.calls == [] and shared_store.requests == []


def test_deployed_with_store_and_budget_conversation_studio_opens_and_its_budget_holds(deployed, shared_store, conversation, monkeypatch):
    monkeypatch.setenv("GUARD_DAILY_CONVERSATION", "2")
    assert ask("GET", "/api/conversation/status").json() == {"available": True, "mock": False}
    assert [ask("POST", "/api/conversation/turn", json=TURN, peer=f"203.0.113.{n}").status_code for n in (1, 2, 3)] == [200, 200, 429]
    assert len(conversation.calls) == 2
    assert all(r["path"] == "/pipeline" and r["authorization"] == f"Bearer {STORE_TOKEN}" for r in shared_store.requests)


def test_after_the_store_is_configured_in_production_writing_studio_works_within_the_default_limits(deployed, shared_store, writing, conversation):
    """The production configuration step: the two store variables are added and nothing else. Writing Studio keeps
    working, now counted in the store with the default limits; the new features stay closed until they get a budget."""
    one_visitor = {"X-Forwarded-For": "198.51.100.20"}
    answers = [ask("POST", "/api/generate", json=WRITE, headers=one_visitor).status_code for _ in range(11)]
    assert answers == [200] * 10 + [429] and len(writing.calls) == 10                       # GUARD_PER_MINUTE defaults to 10
    assert ask("POST", "/api/generate", json=WRITE, headers={"X-Forwarded-For": "198.51.100.21"}).status_code == 200
    assert ask("POST", "/api/conversation/turn", json=TURN, headers={"X-Forwarded-For": "198.51.100.22"}).status_code == 503
    assert conversation.calls == [] and not any(k.startswith("ww:f:") for k in shared_store.values)   # no budget set, none counted


def test_a_half_configured_store_is_no_store_so_writing_studio_is_not_taken_down_by_it(deployed, writing, monkeypatch):
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://store.example.com")                # the token is missing
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200
    assert ask("GET", "/api/conversation/status").json() == {"available": False, "mock": False}


def test_writing_studio_can_be_made_to_require_the_store(deployed, writing, monkeypatch):
    monkeypatch.setenv("GUARD_REQUIRE_FOR_WRITING", "1")
    assert ask("POST", "/api/generate", json=WRITE).status_code == 503
    assert writing.calls == []


@pytest.mark.parametrize("failure", ["status", "command", "unreachable"])
def test_when_the_store_cannot_be_asked_every_guarded_endpoint_refuses(deployed, shared_store, writing, conversation, monkeypatch, failure):
    monkeypatch.setenv("GUARD_DAILY_CONVERSATION", "50")
    if failure == "unreachable":
        monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "http://127.0.0.1:9")
    else:
        shared_store.fail = failure
    for path, body in (("/api/conversation/turn", TURN), ("/api/generate", WRITE)):
        refused = ask("POST", path, json=body)
        assert refused.status_code == 503 and refused.json() == {"detail": usage_guard.TEMPORARILY_UNAVAILABLE}
        assert refused.headers["retry-after"] == "30"
    assert writing.calls == [] and conversation.calls == []


def test_demo_flags_switch_a_feature_off_on_a_deployed_server_instead_of_serving_demo_data(deployed, shared_store, monkeypatch):
    for name, value in {"GUARD_DAILY_CONVERSATION": "5", "GUARD_DAILY_TRANSCRIPTION": "5", "GUARD_DAILY_CLEANUP": "5", "CONVERSATION_STUDIO_MOCK": "1",
                        "DICTATION_ENABLED": "1", "DICTATION_CLEANUP_ENABLED": "1", "DICTATION_MOCK": "1"}.items():
        monkeypatch.setenv(name, value)
    assert ask("GET", "/api/conversation/status").json() == {"available": False, "mock": False}
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 503
    status = ask("GET", "/api/dictation/status").json()
    assert (status["available"], status["cleanup_available"], status["mock"]) == (False, False, False)
    assert ask("POST", "/api/dictation/transcribe", content=webm(2), headers={"Content-Type": "audio/webm"}).status_code == 503
    assert ask("POST", "/api/dictation/cleanup", json={"transcript": "um hello"}).status_code == 503


def test_demo_flags_still_work_off_a_deployed_server(client, monkeypatch):
    monkeypatch.setenv("CONVERSATION_STUDIO_MOCK", "1")
    monkeypatch.setenv("GUARD_PER_MINUTE", "1")
    assert client.get("/api/conversation/status").json() == {"available": True, "mock": True}
    answers = [client.post("/api/conversation/turn", json=TURN) for _ in range(3)]
    assert [a.status_code for a in answers] == [200, 200, 200] and answers[0].json()["mock"] is True


def test_the_client_is_the_platforms_forwarded_address_when_deployed_and_only_the_peer_otherwise(writing, shared_store, monkeypatch):
    monkeypatch.setenv("GUARD_PER_MINUTE", "1")
    forged = lambda address: ask("POST", "/api/generate", json=WRITE, headers={"X-Forwarded-For": address}).status_code
    # Not deployed: the header is not trusted, so changing it does not escape the limit.
    assert [forged("198.51.100.1"), forged("198.51.100.2")] == [200, 429]
    monkeypatch.setenv("VERCEL", "1")
    # Deployed: the platform sets the header, and each address has its own allowance.
    assert [forged("198.51.100.3"), forged("198.51.100.4"), forged("198.51.100.4")] == [200, 200, 429]


def test_no_address_and_no_text_reaches_the_store(deployed, shared_store, writing, monkeypatch):
    monkeypatch.setenv("GUARD_DAILY_WRITING", "5")
    assert ask("POST", "/api/generate", json={"mode": "grammar", "input": "a private sentence"}, headers={"X-Forwarded-For": "198.51.100.77"}).status_code == 200
    sent = json.dumps(shared_store.requests)
    assert "198.51.100.77" not in sent and "private sentence" not in sent and "203.0.113.7" not in sent


def test_deployed_dictation_keeps_its_local_only_gate_even_with_store_and_budget(deployed, shared_store, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "GUARD_DAILY_TRANSCRIPTION": "5", "OPENAI_DICTATION_API_KEY": "sk-test-dictation-own"}.items():
        monkeypatch.setenv(name, value)
    assert ask("POST", "/api/dictation/transcribe", content=webm(2), headers={"Content-Type": "audio/webm"}).status_code == 403
    assert speech.calls == []


# ---------- 2a. Database-free deployment: no store, an explicit declaration, and a key of its own ----------

WRITING_KEY, CONVERSATION_KEY = "sk-test-writing-" + "w" * 30, "sk-test-conversation-" + "c" * 30


@pytest.fixture
def database_free(deployed, monkeypatch):
    """A deployed server as the owner configures it without a store: both declarations and two different keys."""
    monkeypatch.setenv("OPENAI_API_KEY", WRITING_KEY)
    monkeypatch.setenv("OPENAI_CONVERSATION_API_KEY", CONVERSATION_KEY)
    monkeypatch.setenv("GUARD_PLATFORM_CONTROLS", "firewall,spend-limit")


def closed(conversation):
    refused = ask("POST", "/api/conversation/turn", json=TURN)
    return (refused.status_code == 503 and refused.json() == {"detail": usage_guard.UNAVAILABLE} and conversation.calls == []
            and ask("GET", "/api/conversation/status").json() == {"available": False, "mock": False})


def test_database_free_conversation_studio_opens_with_the_declaration_and_its_own_key(database_free, conversation, writing):
    assert ask("GET", "/api/conversation/status").json() == {"available": True, "mock": False}
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 200 and len(conversation.calls) == 1
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200 and len(writing.calls) == 1
    assert usage_guard.store_settings() is None and usage_guard._memory.calls == 0          # nothing is counted anywhere


def test_database_free_without_the_declaration_conversation_studio_stays_closed(database_free, conversation, monkeypatch):
    monkeypatch.setenv("GUARD_PLATFORM_CONTROLS", "")
    assert closed(conversation)


@pytest.mark.parametrize("declaration", ["1", "yes", "true", "firewall", "spend-limit", "firewall,spend-limit,redis", "firewall;spend-limit", "none"])
def test_a_declaration_that_does_not_name_exactly_both_controls_opens_nothing(database_free, conversation, writing, monkeypatch, declaration):
    monkeypatch.setenv("GUARD_PLATFORM_CONTROLS", declaration)
    assert closed(conversation)
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200                      # Writing Studio is not taken down by it


@pytest.mark.parametrize("declaration", ["firewall,spend-limit", " Spend-Limit , FIREWALL ", "spend-limit,firewall"])
def test_the_declaration_is_read_whatever_its_order_case_and_spacing(database_free, conversation, monkeypatch, declaration):
    monkeypatch.setenv("GUARD_PLATFORM_CONTROLS", declaration)
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 200


def test_database_free_conversation_studio_never_falls_back_to_the_writing_studio_key(database_free, conversation, monkeypatch):
    built = []

    class Recorder(FakeStructuredOpenAI):
        def __init__(self, api_key=None, **_):
            super().__init__(model_turn())
            built.append(api_key)
    monkeypatch.setattr(openai_structured, "AsyncOpenAI", Recorder)
    monkeypatch.setattr(openai_structured, "_client", None)
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 200
    assert built == [CONVERSATION_KEY]                                                      # its own key, not the shared one

    for missing in ("", WRITING_KEY):                                                        # no key of its own, or the same key again
        monkeypatch.setenv("OPENAI_CONVERSATION_API_KEY", missing)
        monkeypatch.setattr(openai_structured, "_client", None)
        refused = ask("POST", "/api/conversation/turn", json=TURN)
        assert refused.status_code == 503 and refused.json() == {"detail": usage_guard.UNAVAILABLE}
        assert ask("GET", "/api/conversation/status").json() == {"available": False, "mock": False}
        assert usage_guard.conversation_key() == "" and not openai_structured.has_credentials()
        with pytest.raises(openai_structured.ProviderError):                                 # and no client can be built with the other key
            openai_structured.get_client()
    assert built == [CONVERSATION_KEY]


def test_writing_studio_keeps_its_own_key_whatever_conversation_studio_has(database_free, monkeypatch):
    built = []

    class Recorder(Writing):
        def __init__(self, api_key=None, **_):
            super().__init__()
            built.append(api_key)
    monkeypatch.setattr(server, "AsyncOpenAI", Recorder)
    monkeypatch.setattr(server, "openai_client", None)
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200
    assert built == [WRITING_KEY]
    monkeypatch.setattr(server, "openai_client", None)


def test_which_key_conversation_studio_may_use_in_each_kind_of_server(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", WRITING_KEY)
    assert usage_guard.conversation_key() == WRITING_KEY                                    # local development: one key is enough, as before
    monkeypatch.setenv("OPENAI_CONVERSATION_API_KEY", CONVERSATION_KEY)
    assert usage_guard.conversation_key() == CONVERSATION_KEY                               # its own key is used wherever it is set
    monkeypatch.setenv("OPENAI_CONVERSATION_API_KEY", "")
    monkeypatch.setenv("VERCEL", "1")
    assert usage_guard.conversation_key() == ""                                             # deployed without a store: never the shared key
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://store.example.com")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "token")
    assert usage_guard.conversation_key() == WRITING_KEY                                    # deployed with the store: as before the change


def test_count_limits_without_a_store_close_database_free_conversation_studio_instead_of_pretending(database_free, conversation, writing, monkeypatch):
    for name in ("GUARD_PER_MINUTE", "GUARD_DAILY_CONVERSATION", "GUARD_DAILY_WRITING", "GUARD_CONCURRENT"):
        monkeypatch.setenv(name, "5")
        assert closed(conversation), name
        monkeypatch.setenv(name, "")
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 200


DICTATION_KEY = "sk-test-dictation-" + "d" * 30


@pytest.fixture
def public_dictation(database_free, monkeypatch):
    """Everything a deployed, database-free server needs before dictation answers anyone."""
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_CLEANUP_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1",
                        "OPENAI_DICTATION_API_KEY": DICTATION_KEY}.items():
        monkeypatch.setenv(name, value)


def record(**headers):
    return ask("POST", "/api/dictation/transcribe", content=webm(2), headers={"Content-Type": "audio/webm", **headers})


def dictation_closed(speech, conversation):
    status = ask("GET", "/api/dictation/status").json()
    return ((status["available"], status["cleanup_available"]) == (False, False) and record().status_code == 503
            and ask("POST", "/api/dictation/cleanup", json={"transcript": "um hello"}).status_code == 503
            and speech.calls == [] and conversation.calls == [])


def test_database_free_dictation_opens_with_the_declaration_and_a_key_of_its_own(public_dictation, speech, conversation):
    status = ask("GET", "/api/dictation/status").json()
    assert (status["available"], status["cleanup_available"], status["mock"]) == (True, True, False)
    assert record().status_code == 200 and len(speech.calls) == 1
    conversation.result = cleanup_message()
    assert ask("POST", "/api/dictation/cleanup", json={"transcript": "um we completed seventy interviews"}).status_code == 200
    conversation.result = model_turn()
    assert ask("POST", "/api/conversation/turn", json=TURN).status_code == 200
    # One connection, and every call names the key of its own feature.
    assert [options["api_key"] for options in conversation.options] == [DICTATION_KEY, CONVERSATION_KEY]


def test_database_free_dictation_never_uses_another_features_key(public_dictation, speech, conversation, monkeypatch):
    built = []

    class Recorder(FakeSpeech):
        def __init__(self, api_key=None, **_):
            super().__init__()
            built.append(api_key)
    monkeypatch.setattr(transcription_provider, "AsyncOpenAI", Recorder)
    monkeypatch.setattr(transcription_provider, "_client", None)
    assert record().status_code == 200 and built == [DICTATION_KEY]

    for other in ("", WRITING_KEY, CONVERSATION_KEY):              # no key of its own, or one that belongs to another feature
        monkeypatch.setenv("OPENAI_DICTATION_API_KEY", other)
        monkeypatch.setattr(transcription_provider, "_client", None)
        assert dictation_closed(speech, conversation), other
        assert usage_guard.dictation_key() == "" and not transcription_provider.has_credentials()
        with pytest.raises(transcription_provider.TranscriptionError):
            transcription_provider.get_client()                   # no transcription client can be built with another key
        with pytest.raises(openai_structured.ProviderError):      # and no cleanup request can be sent with one
            asyncio.run(openai_structured.generate_json(feature="dictation_cleanup", model="m", instructions="i", user_content="u", schema={},
                                                        schema_name="s", max_output_tokens=1, timeout=1, max_retries=0))
    assert built == [DICTATION_KEY]


@pytest.mark.parametrize("declaration", ["", "1", "firewall", "firewall,spend-limit,dictation"])
def test_without_the_exact_declaration_database_free_dictation_stays_closed(public_dictation, speech, conversation, monkeypatch, declaration):
    monkeypatch.setenv("GUARD_PLATFORM_CONTROLS", declaration)
    assert dictation_closed(speech, conversation)


def test_count_limits_without_a_store_close_database_free_dictation(public_dictation, speech, conversation, monkeypatch):
    monkeypatch.setenv("GUARD_DAILY_TRANSCRIPTION", "5")
    assert dictation_closed(speech, conversation)


def test_public_dictation_still_needs_its_own_switch(public_dictation, speech, monkeypatch):
    """DICTATION_ALLOW_REMOTE stays the switch for answering anyone but this machine: without it, 403."""
    monkeypatch.setenv("DICTATION_ALLOW_REMOTE", "0")
    assert record().status_code == 403 and ask("GET", "/api/dictation/status").json()["available"] is False
    monkeypatch.setenv("DICTATION_ENABLED", "0")
    assert record().status_code == 503 and speech.calls == []


def test_the_declaration_and_a_conversation_key_alone_do_not_open_dictation(database_free, speech, conversation, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_CLEANUP_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1"}.items():
        monkeypatch.setenv(name, value)
    assert dictation_closed(speech, conversation)                 # Conversation Studio is configured; dictation has no key of its own


def test_with_a_store_deployed_dictation_also_needs_its_own_key(deployed, shared_store, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1", "GUARD_DAILY_TRANSCRIPTION": "5", "OPENAI_API_KEY": WRITING_KEY}.items():
        monkeypatch.setenv(name, value)
    assert record().status_code == 503 and speech.calls == []
    monkeypatch.setenv("OPENAI_DICTATION_API_KEY", DICTATION_KEY)
    assert record().status_code == 200 and len(speech.calls) == 1


def test_which_key_dictation_may_use_in_each_kind_of_server(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", WRITING_KEY)
    assert usage_guard.dictation_key() == WRITING_KEY             # local development: one key is enough, as before
    monkeypatch.setenv("OPENAI_DICTATION_API_KEY", DICTATION_KEY)
    assert usage_guard.dictation_key() == DICTATION_KEY
    monkeypatch.setenv("VERCEL", "1")
    assert usage_guard.dictation_key() == DICTATION_KEY
    monkeypatch.setenv("OPENAI_DICTATION_API_KEY", "")
    assert usage_guard.dictation_key() == ""                      # deployed: never the Writing Studio key
    monkeypatch.setenv("OPENAI_CONVERSATION_API_KEY", CONVERSATION_KEY)
    monkeypatch.setenv("OPENAI_DICTATION_API_KEY", CONVERSATION_KEY)
    assert usage_guard.dictation_key() == ""                      # nor Conversation Studio's


def test_no_dictation_key_appears_in_an_answer_or_a_log(public_dictation, speech, conversation, caplog):
    speech.result = RuntimeError(f"upstream echoed {DICTATION_KEY}")
    with caplog.at_level(logging.DEBUG):
        answers = [ask("GET", "/api/dictation/status"), record(), ask("POST", "/api/dictation/cleanup", json={"transcript": "um hello"})]
        logging.getLogger("server").info("Protection state: %s", usage_guard.guard_state())
    everything = "".join(a.text for a in answers) + caplog.text + json.dumps(usage_guard.guard_state())
    assert DICTATION_KEY not in everything and usage_guard.guard_state()["own_dictation_key"] is True


@pytest.mark.parametrize("writing_key, conversation_key, same_as", [
    (WRITING_KEY, CONVERSATION_KEY, (False, False)),                    # three different keys
    (DICTATION_KEY, CONVERSATION_KEY, (True, False)),                   # the Writing Studio key is the dictation key
    (WRITING_KEY, DICTATION_KEY, (False, True)),                        # Conversation Studio's key is the dictation key
    (DICTATION_KEY, DICTATION_KEY, (True, True)),                       # one key in all three variables
    ("  " + DICTATION_KEY + "\n", CONVERSATION_KEY, (True, False)),     # compared as dictation_key() compares: trimmed
])
def test_the_startup_state_says_which_key_the_dictation_key_repeats_in_booleans_only(public_dictation, speech, conversation,
                                                                                     monkeypatch, caplog, writing_key,
                                                                                     conversation_key, same_as):
    monkeypatch.setenv("OPENAI_API_KEY", writing_key)
    monkeypatch.setenv("OPENAI_CONVERSATION_API_KEY", conversation_key)
    with caplog.at_level(logging.DEBUG):
        state = usage_guard.guard_state()
        logging.getLogger("server").info("Protection state: %s", state)
    assert (state["dictation_key_same_as_writing_key"], state["dictation_key_same_as_conversation_key"]) == same_as
    # It reports the safeguard and changes nothing about it: closed exactly when the key repeats another one.
    assert (usage_guard.dictation_key() == "") is any(same_as)
    assert usage_guard.feature_problem("transcription") == ("dictation_key_is_another_features_key" if any(same_as) else None)
    assert usage_guard.feature_problem("cleanup") == ("dictation_key_is_another_features_key" if any(same_as) else None)
    if any(same_as):
        assert dictation_closed(speech, conversation)
    # True and False only: no value, and no part, length or hash of one.
    assert all(value is None or isinstance(value, (bool, list)) for value in state.values()) and state["daily_budgets"] == []
    written = caplog.text + json.dumps(state)
    assert "sk-" not in written and not any(key in written for key in (WRITING_KEY, CONVERSATION_KEY, DICTATION_KEY))


def test_the_startup_state_reports_no_repeated_key_when_there_is_no_dictation_key(database_free, monkeypatch):
    monkeypatch.delenv("OPENAI_DICTATION_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "")                            # two empty values are not "the same key"
    state = usage_guard.guard_state()
    assert (state["own_dictation_key"], state["dictation_key_same_as_writing_key"], state["dictation_key_same_as_conversation_key"]) == (False, False, False)
    assert usage_guard.feature_problem("transcription") == "no_dictation_key"


def test_smart_dictation_is_complete_and_unchanged_off_a_deployed_server(client, speech, conversation, monkeypatch):
    """Closed publicly, not removed: locally every part of it works as before, with or without the new settings."""
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_CLEANUP_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1",
                        "GUARD_PLATFORM_CONTROLS": "firewall,spend-limit"}.items():
        monkeypatch.setenv(name, value)
    status = client.get("/api/dictation/status").json()
    assert (status["available"], status["cleanup_available"]) == (True, True)
    assert client.post("/api/dictation/transcribe", content=webm(2), headers={"Content-Type": "audio/webm"}).status_code == 200
    conversation.result = cleanup_message()
    assert client.post("/api/dictation/cleanup", json={"transcript": "um we completed seventy interviews"}).status_code == 200
    assert len(speech.calls) == 1 and len(conversation.calls) == 1


def test_database_free_demo_flags_are_still_refused(database_free, conversation, monkeypatch):
    monkeypatch.setenv("CONVERSATION_STUDIO_MOCK", "1")
    assert closed(conversation)


def test_with_a_store_the_declaration_changes_nothing_a_daily_budget_is_still_required(database_free, shared_store, conversation, monkeypatch):
    assert closed(conversation)                                                              # store set, no budget
    monkeypatch.setenv("GUARD_DAILY_CONVERSATION", "1")
    assert [ask("POST", "/api/conversation/turn", json=TURN, peer=f"203.0.113.{n}").status_code for n in (1, 2)] == [200, 429]


def test_neither_key_appears_in_an_answer_or_a_log(database_free, conversation, writing, caplog):
    conversation.result = ValueError(f"upstream echoed {CONVERSATION_KEY} and {WRITING_KEY}")
    with caplog.at_level(logging.DEBUG):
        answers = [ask("GET", "/api/conversation/status"), ask("POST", "/api/conversation/turn", json=TURN), ask("POST", "/api/generate", json=WRITE)]
        logging.getLogger("server").info("Protection state: %s", usage_guard.guard_state())
    everything = "".join(a.text for a in answers) + caplog.text + json.dumps(usage_guard.guard_state())
    assert CONVERSATION_KEY not in everything and WRITING_KEY not in everything
    assert usage_guard.guard_state()["platform_controls_declared"] is True and usage_guard.guard_state()["own_conversation_key"] is True


# ---------- 2b. Many requests at the same moment, and requests that are interrupted ----------

def test_parallel_requests_cannot_pass_a_budget_together(shared_store, writing, monkeypatch):
    """Forty requests arrive at once from forty addresses; the store interleaves their commands. A count is one atomic
    INCR whose answer decides, so exactly as many requests as the budget allows reach the provider: never more."""
    monkeypatch.setenv("GUARD_DAILY_WRITING", "7")
    shared_store.jitter = True

    async def scenario():
        clients = [httpx2.AsyncClient(transport=httpx2.ASGITransport(app=server.app, client=(f"203.0.113.{n}", 1)), base_url="http://writewise.test")
                   for n in range(40)]
        try:
            return await asyncio.gather(*(c.post("/api/generate", json=WRITE) for c in clients))
        finally:
            await asyncio.gather(*(c.aclose() for c in clients))

    statuses = sorted(r.status_code for r in asyncio.run(scenario()))
    assert statuses == [200] * 7 + [429] * 33 and len(writing.calls) == 7
    assert shared_store.values[next(k for k in shared_store.values if k.startswith("ww:f:writing:"))] == 40   # refused requests are counted too
    assert all(not held for held in shared_store.sets.values())                                               # and every lease came back


def test_parallel_requests_cannot_run_past_the_concurrency_limit_together(shared_store, writing, monkeypatch):
    """Thirty requests arrive at once while the provider is slow. Each adds its lease before it counts the leases, so the
    requests inside the provider never number more than the limit; a request may be refused that could just have fitted."""
    monkeypatch.setenv("GUARD_CONCURRENT", "3")
    shared_store.jitter = True
    inside = {"now": 0, "peak": 0}

    async def scenario():
        release = asyncio.Event()

        async def hold():
            inside["now"] += 1
            inside["peak"] = max(inside["peak"], inside["now"])
            await release.wait()
            inside["now"] -= 1
        writing.hold = hold
        clients = [httpx2.AsyncClient(transport=httpx2.ASGITransport(app=server.app, client=(f"203.0.113.{n}", 1)), base_url="http://writewise.test")
                   for n in range(30)]
        try:
            tasks = [asyncio.create_task(c.post("/api/generate", json=WRITE)) for c in clients]
            for _ in range(2000):
                if sum(t.done() for t in tasks) + inside["now"] == len(tasks):
                    break
                await asyncio.sleep(0.01)
            settled = (sum(t.done() for t in tasks), inside["now"])
            release.set()
            return settled, await asyncio.gather(*tasks)
        finally:
            await asyncio.gather(*(c.aclose() for c in clients))

    (refused, admitted), answers = asyncio.run(scenario())
    assert refused + admitted == 30 and 1 <= admitted <= 3 and inside["peak"] <= 3
    assert sorted(r.status_code for r in answers) == [200] * admitted + [429] * refused
    assert all(not held for held in shared_store.sets.values())


def test_a_request_whose_store_answer_is_lost_is_refused_counted_and_leaves_no_lease(shared_store, writing, monkeypatch):
    monkeypatch.setenv("GUARD_DAILY_WRITING", "5")
    monkeypatch.setenv("GUARD_CONCURRENT", "1")
    shared_store.fail = "answer lost once"
    refused = ask("POST", "/api/generate", json=WRITE)
    assert refused.status_code == 503 and writing.calls == []
    assert shared_store.values[next(k for k in shared_store.values if k.startswith("ww:f:writing:"))] == 1    # counted: never under-counted
    assert all(not held for held in shared_store.sets.values())                                               # its lease was taken back
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200                                         # and the slot is free


def test_a_lease_left_by_a_killed_function_stops_counting_when_it_expires(shared_store):
    import os
    store = usage_store.RedisRestStore(os.environ["UPSTASH_REDIS_REST_URL"], STORE_TOKEN)
    assert asyncio.run(store.enter([], [("ww:c:all", "killed", 0.2)])) == ([], [1])     # never returned
    assert asyncio.run(store.enter([], [("ww:c:all", "second", 30)])) == ([], [2])      # still counted while it could be running
    time.sleep(0.3)
    assert asyncio.run(store.enter([], [("ww:c:all", "third", 30)])) == ([], [2])       # gone once its time is over


def test_every_lease_outlives_the_longest_its_request_can_run_by_a_margin():
    """A lease that expired while its request still ran would let one more request in. The margin is also what the
    clocks of two server instances may differ by."""
    paths = {feature: path for path, feature in usage_guard.FEATURES.items()}
    for feature, lease in usage_guard.LEASE_SECONDS.items():
        assert lease - request_security.MAX_SECONDS[paths[feature]] >= 30, feature


# ---------- 3. The store client itself ----------

def test_the_store_address_must_be_https_unless_it_is_this_machine():
    with pytest.raises(usage_store.StoreError):
        usage_store.RedisRestStore("http://store.example.com", "token")
    with pytest.raises(usage_store.StoreError):
        usage_store.RedisRestStore("https://store.example.com", "")
    usage_store.RedisRestStore("https://store.example.com", "token")
    usage_store.RedisRestStore("http://127.0.0.1:1", "token")


def test_a_wrong_token_is_a_store_error_and_the_token_is_never_logged(shared_store, caplog):
    store = usage_store.RedisRestStore(f"http://127.0.0.1:{shared_store_port(shared_store)}", "wrong-" + STORE_TOKEN)
    with caplog.at_level(logging.DEBUG), pytest.raises(usage_store.StoreError) as error:
        asyncio.run(store.enter([("k", 60)], []))
    assert "401" in str(error.value) and STORE_TOKEN not in str(error.value) and STORE_TOKEN not in caplog.text


def shared_store_port(redis):
    import os
    return int(os.environ["UPSTASH_REDIS_REST_URL"].rsplit(":", 1)[1])


def test_memory_and_redis_stores_count_and_lease_alike(shared_store):
    import os
    redis = usage_store.RedisRestStore(os.environ["UPSTASH_REDIS_REST_URL"], STORE_TOKEN)
    for store in (usage_store.MemoryStore(), redis):
        async def scenario():
            a = await store.enter([("count", 60)], [("lease", "one", 30)])
            b = await store.enter([("count", 60)], [("lease", "two", 30)])
            await store.leave([("lease", "one")])
            c = await store.enter([("count", 60)], [("lease", "three", 30)])
            return a, b, c
        assert asyncio.run(scenario()) == (([1], [1]), ([2], [2]), ([3], [2]))


def test_a_lease_that_is_never_returned_expires_by_itself():
    now = [1000.0]
    store = usage_store.MemoryStore(clock=lambda: now[0])
    assert asyncio.run(store.enter([], [("lease", "crashed", 30)])) == ([], [1])
    now[0] += 31
    assert asyncio.run(store.enter([], [("lease", "next", 30)])) == ([], [1])


# ---------- 4. Size, time and headers of every request ----------

def test_a_request_larger_than_its_limit_is_refused_before_it_is_read(client, writing):
    big = client.post("/api/generate", content=b'{"mode":"grammar","input":"' + b"x" * 300_000 + b'"}', headers={"Content-Type": "application/json"})
    assert big.status_code == 413 and big.json() == {"detail": request_security.TOO_LARGE}
    assert writing.calls == []


def test_a_body_without_a_declared_length_is_cut_off_at_the_limit(writing):
    async def chunks():
        yield b'{"mode":"grammar","input":"'
        for _ in range(40):
            yield b"x" * 10_000
        yield b'"}'
    refused = ask("POST", "/api/generate", content=chunks(), headers={"Content-Type": "application/json"})
    assert refused.status_code == 413 and writing.calls == []


def test_routes_without_a_body_accept_only_small_requests(client):
    assert client.post("/api/unknown", content=b"x" * 20_000).status_code == 413


def test_a_request_that_runs_too_long_is_stopped_with_a_clear_answer_and_frees_its_slot(client, writing, monkeypatch):
    monkeypatch.setitem(request_security.MAX_SECONDS, "/api/generate", 0.2)
    monkeypatch.setenv("GUARD_CONCURRENT_PER_CLIENT", "1")

    async def hold():
        await asyncio.sleep(30)
    writing.hold = hold
    stopped = client.post("/api/generate", json=WRITE)
    assert stopped.status_code == 504 and stopped.json() == {"detail": request_security.TOOK_TOO_LONG}
    writing.hold = None
    assert client.post("/api/generate", json=WRITE).status_code == 200


def test_time_limits_fit_under_the_platform_limit_and_cover_the_providers_own_timeouts():
    assert max(request_security.MAX_SECONDS.values()) <= 300 - 30                     # the serverless limit, with room to answer
    assert request_security.MAX_SECONDS["/api/generate"] >= server.OPENAI_TIMEOUT_SECONDS * (server.OPENAI_MAX_RETRIES + 1)
    for feature, path in (("conversation", "/api/conversation/turn"), ("transcription", "/api/dictation/transcribe")):
        assert usage_guard.LEASE_SECONDS[feature] >= request_security.MAX_SECONDS[path]   # a lease outlives its request
    assert usage_guard.LEASE_SECONDS["writing"] >= request_security.MAX_SECONDS["/api/generate"]


@pytest.mark.parametrize("method,path,body,status", [
    ("GET", "/api/", None, 200), ("GET", "/api/dictation/status", None, 200), ("POST", "/api/generate", {"mode": "nonsense", "input": "x"}, 400),
    ("POST", "/api/conversation/turn", {"surprise": 1}, 400), ("GET", "/api/nothing-here", None, 404),
])
def test_every_api_answer_carries_the_security_headers(client, method, path, body, status):
    answer = client.request(method, path, json=body)
    assert answer.status_code == status
    assert answer.headers["x-content-type-options"] == "nosniff" and answer.headers["cache-control"] == "no-store"
    assert answer.headers["x-frame-options"] == "DENY" and answer.headers["referrer-policy"] == "no-referrer"
    assert answer.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"


# ---------- 5. Other websites ----------

def test_cors_never_accepts_a_wildcard_and_never_credentials(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "*")
    assert request_security.cors_options(deployed=True)["allow_origins"] == []
    monkeypatch.setenv("CORS_ORIGINS", "https://writewise.example, *, https://evil.example/path, http://localhost:3000/")
    options = request_security.cors_options(deployed=True)
    assert options["allow_origins"] == ["https://writewise.example", "http://localhost:3000"]
    assert options["allow_credentials"] is False and "allow_origin_regex" not in options
    assert options["allow_methods"] == ["GET", "POST"] and options["allow_headers"] == ["Content-Type"]


def test_cors_unset_means_no_other_site_when_deployed_and_local_pages_only_otherwise(monkeypatch):
    import re
    monkeypatch.setenv("CORS_ORIGINS", "")
    assert request_security.cors_options(deployed=True) == {"allow_origins": [], "allow_credentials": False, "allow_methods": ["GET", "POST"],
                                                            "allow_headers": ["Content-Type"], "max_age": 600}
    local = re.compile(request_security.cors_options(deployed=False)["allow_origin_regex"])
    assert local.fullmatch("http://localhost:3000") and local.fullmatch("http://127.0.0.1:3001")
    for origin in ("https://localhost.evil.example", "http://localhost.evil.example:3000", "http://127.0.0.1.evil.example", "https://evil.example"):
        assert not local.fullmatch(origin)


def test_the_running_application_gives_another_website_no_access(client):
    preflight = client.options("/api/generate", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in preflight.headers
    answer = client.get("/api/", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in answer.headers and "access-control-allow-credentials" not in answer.headers


# ---------- 6. What leaves the server, and what is written down ----------

def test_writing_studio_asks_the_provider_not_to_keep_anything_in_every_mode(client, writing):
    for mode in sorted(server.VALID_MODES):
        assert client.post("/api/generate", json={"mode": mode, "input": "Please fix this sentence for me."}).status_code == 200
    assert len(writing.calls) == len(server.VALID_MODES) and all(call["store"] is False for call in writing.calls)


def test_conversation_studio_and_cleanup_ask_the_provider_not_to_keep_anything(client, conversation, monkeypatch):
    assert client.post("/api/conversation/turn", json=TURN).status_code == 200
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1", "DICTATION_CLEANUP_ENABLED": "1"}.items():
        monkeypatch.setenv(name, value)
    conversation.result = cleanup_message()
    assert client.post("/api/dictation/cleanup", json={"transcript": "um we completed seventy interviews"}).status_code == 200
    assert len(conversation.calls) == 2 and all(call["store"] is False for call in conversation.calls)


def test_secrets_are_removed_from_every_field_before_writing_studio_sends_them(client, writing):
    key, token = "sk-proj-" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4", "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
    body = {"mode": "email", "input": f"Tell Ravi the key is {key}.", "context": f"token {token}", "experience": f"password: hunter2secret99",
            "target_role": "Engineer", "skills": "Python"}
    answer = client.post("/api/generate", json=body).json()
    sent = writing.calls[-1]["input"]
    assert key not in sent and token not in sent and "hunter2secret99" not in sent
    assert sent.count("[REDACTED SECRET]") >= 3 and answer["secrets_redacted"] == 3
    clean = client.post("/api/generate", json={"mode": "email", "input": "Tell Ravi the meeting is at 3 pm."}).json()
    assert clean["secrets_redacted"] is None


def test_no_log_line_holds_a_users_text_a_secret_or_a_traceback(client, writing, conversation, caplog):
    private, key = "my salary is 87 lakh", "sk-proj-" + "Zz9Yy8Xx7Ww6Vv5Uu4Tt3Ss2Rr1Q"
    writing.result = RuntimeError(f"upstream said: {private} {key}")
    conversation.result = ValueError(f"cannot parse: {private} {key}")
    with caplog.at_level(logging.DEBUG):
        assert client.post("/api/generate", json={"mode": "grammar", "input": f"{private} {key}"}).status_code == 500
        assert client.post("/api/conversation/turn", json={"received_message": f"{private} {key}", "intent": private}).status_code == 500
        logging.getLogger("anything").error("a careless line with %s", key)
        try:
            raise KeyError(private)
        except KeyError:
            logging.getLogger("anything").exception("careless traceback")
    text = caplog.text + "".join(str(record.__dict__) for record in caplog.records)
    assert private not in text and key not in text and "Traceback" not in text
    assert "error=RuntimeError" in caplog.text and "error=KeyError" in caplog.text    # the kind and the place are kept
    assert all(record.exc_info is None and record.args is None for record in caplog.records)


def test_no_answer_ever_contains_the_key_or_a_model_name(client, writing, conversation, monkeypatch):
    import os
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-" + "k" * 40)
    answers = [client.get("/api/"), client.get("/api/conversation/status"), client.get("/api/dictation/status"),
               client.post("/api/generate", json=WRITE), client.post("/api/conversation/turn", json=TURN),
               client.post("/api/generate", json={"mode": "nonsense", "input": "x"}), client.get("/openapi.json")]
    for answer in answers:
        body = answer.text + json.dumps(dict(answer.headers))
        assert os.environ["OPENAI_API_KEY"] not in body
        if answer.request.url.path != "/openapi.json":
            assert "gpt-" not in body
    assert set(client.get("/api/conversation/status").json()) == {"available", "mock"}


# ---------- 7. Recordings: the audio itself is counted, and what cannot be counted is refused ----------

SHAPES = [("webm", lambda s: audio_samples.webm_opus(s)), ("webm", lambda s: audio_samples.webm_opus(s, packet=audio_samples.OPUS_20_MS, packet_ms=20)),
          ("ogg", lambda s: audio_samples.ogg_opus(s)), ("mp4", lambda s: audio_samples.mp4_aac(s)),
          ("mp4", lambda s: audio_samples.mp4_aac(s, fragments=False)), ("wav", lambda s: audio_samples.wav_pcm(s))]
MIME = {"webm": "audio/webm", "ogg": "audio/ogg", "mp4": "audio/mp4", "wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg"}


@pytest.mark.parametrize("container,build", SHAPES)
@pytest.mark.parametrize("seconds", [2, 89, 400])
def test_the_audio_of_every_browser_format_is_counted(container, build, seconds):
    data = build(seconds)
    assert dictation.sniff_container(data) == container
    assert audio_validation.measured_seconds(data, container) == pytest.approx(seconds, abs=0.1)
    assert audio_validation.duration_seconds(data, container) == pytest.approx(seconds, abs=0.3)      # what the file declares agrees


def test_every_opus_packet_form_is_counted_or_refused_and_never_more_than_120_ms():
    lengths = set()
    for first in range(256):
        for count in (0, 1, 2, 3, 6, 12, 48, 63):
            try:
                lengths.add(audio_validation.opus_packet_ms(bytes([first, count])))
            except audio_validation.Unmeasurable:
                pass
    assert min(lengths) == 2.5 and max(lengths) == 120
    assert audio_validation.opus_packet_ms(b"\x08") == 20 and audio_validation.opus_packet_ms(b"\x1b\x02") == 120
    for bad in (b"", b"\x1b", b"\x1b\x00", b"\x1b\x03"):          # empty, no count, zero frames, 180 ms
        with pytest.raises(audio_validation.Unmeasurable):
            audio_validation.opus_packet_ms(bad)


def test_timestamps_that_understate_the_audio_change_nothing(client, speech, monkeypatch):
    """The forged recording of limit 5: ten minutes of audio that declare five seconds. The count sees ten minutes."""
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1"}.items():
        monkeypatch.setenv(name, value)
    for container, forged in (("webm", audio_samples.webm_opus(600, declared_seconds=5)), ("ogg", audio_samples.ogg_opus(600, declared_seconds=5)),
                              ("mp4", audio_samples.mp4_aac(600, declared_seconds=5))):
        assert audio_validation.duration_seconds(forged, container) < 10
        assert audio_validation.measured_seconds(forged, container) == pytest.approx(600, abs=0.1)
        refused = client.post("/api/dictation/transcribe", content=forged, headers={"Content-Type": MIME[container]})
        assert refused.status_code == 413 and refused.json() == {"detail": dictation.RECORDING_TOO_LONG}, container
    assert len(audio_samples.webm_opus(600, declared_seconds=5)) < 150_000 and speech.calls == []       # small in bytes, long in sound


def test_timestamps_that_overstate_the_audio_are_refused_too(client, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1"}.items():
        monkeypatch.setenv(name, value)
    stretched = audio_samples.webm_opus(5, declared_seconds=600)
    assert audio_validation.measured_seconds(stretched, "webm") == pytest.approx(5, abs=0.1)
    assert client.post("/api/dictation/transcribe", content=stretched, headers={"Content-Type": "audio/webm"}).status_code == 413
    assert speech.calls == []


def _hidden_after_junk():
    whole = audio_samples.webm_opus(2)
    return whole + b"\x00" * 40 + whole[whole.index(b"\x1f\x43\xb6\x75"):]        # a reader that resynchronises would find more audio


UNCOUNTABLE = {
    "webm: only the first bytes of a file": ("webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 200),
    "webm: bytes after the recording": ("webm", audio_samples.webm_opus(2) + b"\x00" * 64),
    "webm: audio hidden behind junk": ("webm", _hidden_after_junk()),
    "webm: two tracks": ("webm", audio_samples.webm_opus(2, tracks=2)),
    "webm: another codec": ("webm", audio_samples.webm_opus(2, codec=b"A_VORBIS")),
    "webm: a video track": ("webm", audio_samples.webm_opus(2, track_type=1, codec=b"V_VP8")),
    "webm: several frames in one block": ("webm", audio_samples.webm_opus(2, lacing=0x02)),
    "webm: a compressed or encrypted track": ("webm", audio_samples.webm_opus(2, extra_track_entry=b"\x6d\x80\x81\x00")),
    "webm: a packet that says nothing": ("webm", audio_samples.webm_opus(2, packet=b"")),
    "webm: an impossible packet": ("webm", audio_samples.webm_opus(2, packet=b"\x1b\x03")),
    "webm: cut off in the middle": ("webm", audio_samples.webm_opus(2)[:-2]),
    "webm: no audio at all": ("webm", audio_samples.webm_opus(0)),
    "ogg: only the first bytes of a file": ("ogg", b"OggS" + b"\x00" * 200),
    "ogg: junk between pages": ("ogg", audio_samples.ogg_opus(1) + b"\x00" * 30 + audio_samples.ogg_opus(1)),
    "ogg: a second stream": ("ogg", audio_samples.ogg_opus(1) + audio_samples._page(0, 0, [b"OpusHead" + b"\x00" * 11], serial=b"\x02\x00\x00\x00")),
    "ogg: another codec": ("ogg", audio_samples.ogg_opus(1).replace(b"OpusHead", b"\x01vorbis\x00")),
    "ogg: cut off in the middle": ("ogg", audio_samples.ogg_opus(2)[:-5]),
    "mp4: only the first bytes of a file": ("mp4", b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 200),
    "mp4: bytes after the recording": ("mp4", audio_samples.mp4_aac(2) + b"\x00" * 9),
    "mp4: two tracks": ("mp4", audio_samples.mp4_aac(2, tracks=2)),
    "mp4: a video track": ("mp4", audio_samples.mp4_aac(2, handler=b"vide")),
    "mp4: another codec": ("mp4", audio_samples.mp4_aac(2, entry=b"Opus")),
    "mp4: not AAC LC": ("mp4", audio_samples.mp4_aac(2, config=b"\x09\x88")),
    "mp4: a fragment of another track": ("mp4", audio_samples.mp4_aac(2, fragment_track=2)),
    "wav: compressed": ("wav", audio_samples.wav_pcm(2, kind=0x55)),
    "flac: declares its own length": ("flac", b"fLaC\x80\x00\x00\x22" + b"\x00" * 10 + ((16_000 << 44) | (15 << 36) | 32_000).to_bytes(8, "big") + b"\x00" * 16),
    "mp3: no reliable count": ("mp3", b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 50),
}


@pytest.mark.parametrize("what", sorted(UNCOUNTABLE))
def test_a_recording_that_cannot_be_counted_completely_is_refused_and_reaches_no_provider(client, speech, monkeypatch, what):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1"}.items():
        monkeypatch.setenv(name, value)
    container, data = UNCOUNTABLE[what]
    assert dictation.sniff_container(data) == container
    with pytest.raises(audio_validation.Unmeasurable):
        audio_validation.measured_seconds(data, container)
    refused = client.post("/api/dictation/transcribe", content=data, headers={"Content-Type": MIME[container]})
    assert refused.status_code == 415 and refused.json() == {"detail": dictation.RECORDING_NOT_MEASURABLE}
    assert speech.calls == []


@pytest.mark.parametrize("container,build", SHAPES)
def test_broken_or_hostile_bytes_are_refused_or_counted_and_never_raise_anything_else(container, build):
    whole = build(20)
    for cut in list(range(0, min(len(whole), 600), 7)) + [len(whole) - 1]:
        for data in (whole[:cut], whole[:cut] + b"\xff" * 64, b"\x00" * cut, whole[:cut] + whole[::-1], whole[cut:]):
            try:
                assert audio_validation.measured_seconds(data, container) > 0
            except audio_validation.Unmeasurable:
                pass
            seconds = audio_validation.duration_seconds(data, container)
            assert seconds is None or seconds > 0
    with pytest.raises(audio_validation.Unmeasurable):
        audio_validation.measured_seconds(b"", container)


def test_counting_is_bounded_whatever_the_upload_contains():
    """Three megabytes of the smallest possible elements: refused after a fixed number of steps, not after minutes."""
    floods = {"webm": audio_samples.webm_opus(0) + b"\xec\x80" * 1_400_000, "ogg": audio_samples._page(0, 0, []) * 100_000,
              "mp4": audio_samples.mp4_aac(1)[:24] + b"\x00\x00\x00\x08free" * 370_000}
    for container, data in floods.items():
        started = time.monotonic()
        with pytest.raises(audio_validation.Unmeasurable):
            audio_validation.measured_seconds(data, container)
        assert time.monotonic() - started < 10, container


def test_a_recording_longer_than_the_limit_is_refused_whatever_its_size(client, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1"}.items():
        monkeypatch.setenv(name, value)
    upload = lambda data, kind="audio/webm": client.post("/api/dictation/transcribe", content=data, headers={"Content-Type": kind})
    long = upload(webm(600))
    assert long.status_code == 413 and long.json() == {"detail": dictation.RECORDING_TOO_LONG}
    assert upload(audio_samples.ogg_opus(120), "audio/ogg").status_code == 413
    assert upload(audio_samples.mp4_aac(120), "audio/mp4").status_code == 413 and speech.calls == []
    assert upload(webm(dictation.MAX_RECORDING_SECONDS + 3)).status_code == 200      # the browser's last chunk may run slightly over
    assert upload(audio_samples.ogg_opus(30), "audio/ogg").status_code == 200
    assert upload(audio_samples.mp4_aac(30), "audio/mp4").status_code == 200 and len(speech.calls) == 3


def test_demo_mode_measures_recordings_like_every_other_mode(client, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_MOCK": "1"}.items():
        monkeypatch.setenv(name, value)
    upload = lambda data: client.post("/api/dictation/transcribe", content=data, headers={"Content-Type": "audio/webm"})
    assert upload(webm(2)).status_code == 200 and upload(webm(2)).json()["mock"] is True
    assert upload(b"\x1a\x45\xdf\xa3" + b"\x00" * 200).status_code == 415 and upload(webm(600)).status_code == 413
    assert speech.calls == []


def test_the_upload_limit_in_bytes_is_enforced_twice(client, speech, monkeypatch):
    for name, value in {"DICTATION_ENABLED": "1", "DICTATION_ALLOW_REMOTE": "1"}.items():
        monkeypatch.setenv(name, value)
    assert request_security.MAX_BODY_BYTES["/api/dictation/transcribe"] >= dictation.MAX_AUDIO_BYTES
    assert request_security.MAX_BODY_BYTES["/api/dictation/transcribe"] < 4_500_000        # the platform's own request limit
    over = client.post("/api/dictation/transcribe", content=webm(2) + b"\x00" * dictation.MAX_AUDIO_BYTES, headers={"Content-Type": "audio/webm"})
    assert over.status_code == 413 and speech.calls == []


# ---------- 8. The deployment configuration ----------

def test_vercel_json_keeps_the_original_deployment_and_adds_only_page_headers():
    config = json.loads((REPO / "vercel.json").read_text(encoding="utf-8"))
    assert config["installCommand"] == "cd frontend && npm ci" and config["buildCommand"] == "cd frontend && npm run build"
    assert config["outputDirectory"] == "frontend/build" and config["framework"] is None
    assert config["functions"] == {"api/index.py": {"excludeFiles": "{frontend/**,memory/**,tests/**,backend/tests/**,docs/**,evaluation/**,**/.env}"}}
    assert config["rewrites"] == [{"source": "/api/(.*)", "destination": "/api/index"}]
    assert set(config) == {"$schema", "framework", "installCommand", "buildCommand", "outputDirectory", "functions", "rewrites", "headers"}
    (rule,) = config["headers"]
    headers = {h["key"]: h["value"] for h in rule["headers"]}
    assert rule["source"] == "/(.*)"
    policy = dict(part.strip().split(" ", 1) for part in headers["Content-Security-Policy"].split(";"))
    assert "'unsafe-inline'" not in policy["script-src"] and "'unsafe-eval'" not in policy["script-src"] and "*" not in policy["script-src"]
    assert policy["default-src"] == "'self'" and policy["connect-src"] == "'self'" and policy["frame-ancestors"] == "'none'"
    assert policy["object-src"] == "'none'" and policy["base-uri"] == "'self'"
    assert "microphone=(self)" in headers["Permissions-Policy"] and "camera=()" in headers["Permissions-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff" and headers["X-Frame-Options"] == "DENY"


def test_no_environment_file_and_no_secret_shaped_value_is_tracked_in_the_example():
    example = (REPO / "backend" / ".env.example").read_text(encoding="utf-8")
    assert "OPENAI_API_KEY=\n" in example
    for line in example.splitlines():
        name, _, value = line.lstrip("# ").partition("=")
        if name.endswith(("_KEY", "_TOKEN", "_SECRET")):
            assert value.strip() == "", name
