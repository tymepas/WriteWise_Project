"""Which usage guard a request gets is decided by the endpoint that runs, not by the address it seems to have (December 2026).

Until then the guard compared request.url.path with a table and let everything pass that it did not find there. That address is put
together from the Host header, so it could name another path than the one that was routed (GHSA-86qp-5c8j-p5mr). Offline, with fake
providers. Here the address is simply made to lie: what the guard does must not depend on it, whatever a framework makes of a header."""
import ast
import asyncio
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
import starlette.requests
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

import openai_structured
import request_security
import server
import transcription_provider
import usage_guard
from test_conversation_studio import model_turn
from test_dictation import cleanup_message
from test_security import TURN, WRITE, ask, client, conversation, database_free, deployed, fresh_counters, speech, webm, writing  # noqa: F401  (fixtures)

REPO = Path(__file__).resolve().parents[2]
SPENDING = {"/api/generate": "writing", "/api/conversation/turn": "conversation", "/api/dictation/transcribe": "transcription", "/api/dictation/cleanup": "cleanup"}
READING = {"/api/", "/api/conversation/status", "/api/dictation/status"}


@pytest.fixture
def lying_address(monkeypatch):
    """Every request says that it was sent to another path. The router does not look at this, and neither may the guard."""
    monkeypatch.setattr(starlette.requests.HTTPConnection, "url", property(lambda self: SimpleNamespace(path="/another/path", hostname="another.example")))


@pytest.fixture
def providers(writing, conversation, speech, monkeypatch):  # noqa: F811
    """How often each provider was asked, and one request for each feature. Every daily budget is one request."""
    for name in ("DICTATION_ENABLED", "DICTATION_ALLOW_REMOTE", "DICTATION_CLEANUP_ENABLED", *usage_guard.DAILY_SETTING.values()):
        monkeypatch.setenv(name, "1")
    requests = {"writing": {"json": WRITE}, "conversation": {"json": TURN}, "cleanup": {"json": {"transcript": "um we meet on friday"}},
                "transcription": {"content": webm(2), "headers": {"Content-Type": "audio/webm"}}}

    def send(feature):
        if feature in ("conversation", "cleanup"):  # both use the client for structured answers
            conversation.result = model_turn() if feature == "conversation" else cleanup_message(cleaned_transcript="We meet on Friday.", review_notes=[], possible_corrections=[])
        return ask("POST", next(p for p, f in SPENDING.items() if f == feature), **requests[feature])
    return SimpleNamespace(send=send, calls=lambda: len(writing.calls) + len(conversation.calls) + len(speech.calls))


# ---------- Every operation has the guard that belongs to it ----------

@pytest.mark.parametrize("feature", SPENDING.values())
def test_a_budget_holds_whatever_the_address_says(providers, lying_address, feature):
    answers = [providers.send(feature) for _ in range(3)]
    assert [a.status_code for a in answers] == [200, 429, 429], answers[0].text
    assert providers.calls() == 1 and answers[1].json()["detail"] == usage_guard.BUDGET_SPENT
    assert usage_guard._memory.calls >= 3  # each of them was counted


@pytest.mark.parametrize("feature", SPENDING.values())
def test_each_endpoint_uses_its_own_budget_and_no_other(providers, monkeypatch, feature):
    for name in usage_guard.DAILY_SETTING.values():
        monkeypatch.setenv(name, "")
    monkeypatch.setenv(usage_guard.DAILY_SETTING[feature], "1")
    assert [providers.send(feature).status_code for _ in range(2)] == [200, 429]
    others = [f for f in SPENDING.values() if f != feature]
    assert [providers.send(f).status_code for f in others for _ in range(2)] == [200] * 6


def test_a_closed_feature_stays_closed_whatever_the_address_says(database_free, conversation, lying_address, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GUARD_PLATFORM_CONTROLS", "")  # deployed with its own key, but the owner has not declared the platform's limits
    refused = ask("POST", "/api/conversation/turn", json=TURN)
    assert refused.status_code == 503 and refused.json() == {"detail": usage_guard.UNAVAILABLE} and conversation.calls == []


def test_the_operations_of_the_application_are_known_and_marked(monkeypatch):
    """The router says which endpoint it chose; the guard is asked what it makes of it. A new operation has to be added here."""
    offered = {(method.upper(), path) for path, item in server.app.openapi()["paths"].items() for method in item}
    assert offered == {("POST", p) for p in SPENDING} | {("GET", p) for p in READING}
    seen, original = {}, usage_guard.routed_feature

    def watch(request):
        seen[request.method, request.scope["path"]] = original(request)
        raise usage_guard.Refused(503, "stopped by the test")  # nothing runs
    monkeypatch.setattr(usage_guard, "routed_feature", watch)
    for method, path in offered:
        assert ask(method, path, **({"json": {**WRITE, **TURN, "transcript": "x"}} if path == "/api/generate" else {"json": TURN} if "turn" in path else {"json": {"transcript": "x"}} if method == "POST" else {})).status_code == 503
    assert seen == {("POST", p): f for p, f in SPENDING.items()} | {("GET", p): None for p in READING}


def test_no_route_hides_from_the_schema_and_each_provider_is_called_from_marked_endpoints_only():
    routes, marked = [], {}
    for name in ("server.py", "conversation_studio.py", "dictation.py"):
        for node in ast.walk(ast.parse((REPO / "backend" / name).read_text(encoding="utf-8"))):
            for d in getattr(node, "decorator_list", []):
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in ("get", "post", "put", "patch", "delete", "api_route", "route", "websocket"):
                    routes.append(node.name)
                    assert "include_in_schema" not in {k.arg for k in d.keywords}
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == "spends":
                    marked[node.name] = d.args[0].value
    assert len(routes) == len(SPENDING) + len(READING)
    assert marked == {"generate_text": "writing", "conversation_turn": "conversation", "dictation_transcribe": "transcription", "dictation_cleanup": "cleanup"}


def test_size_and_time_limits_name_the_same_operations():
    assert usage_guard.FEATURES == SPENDING
    assert set(request_security.MAX_BODY_BYTES) == set(request_security.MAX_SECONDS) == set(SPENDING)
    # An address that is not in these tables gets the strictest limits, so a mismatch can refuse a request and never widen one.
    assert request_security.DEFAULT_MAX_BODY_BYTES < min(request_security.MAX_BODY_BYTES.values())
    assert request_security.DEFAULT_MAX_SECONDS < min(request_security.MAX_SECONDS.values())


# ---------- What is not known is refused ----------

@pytest.fixture
def small():
    """An application of its own behind the same guard, with endpoints that somebody forgot to mark or marked wrongly."""
    ran, app, router = [], FastAPI(), APIRouter(prefix="/api")

    @router.post("/forgotten")
    async def forgotten():
        ran.append("forgotten")

    @router.post("/misspelled")
    async def misspelled():
        ran.append("misspelled")
    misspelled.usage_feature = "writting"

    @router.get("/read")
    async def read():
        return {"ok": True}

    @router.get("/spends")
    @usage_guard.spends("writing")
    async def reading_that_spends():
        ran.append("spends")
    app.include_router(router, dependencies=[Depends(usage_guard.protect)])
    app.add_exception_handler(usage_guard.Refused, usage_guard.refused_response)
    return SimpleNamespace(client=TestClient(app), ran=ran)


@pytest.mark.parametrize("name", ["forgotten", "misspelled"])
def test_an_endpoint_without_a_valid_mark_does_not_run(small, name):
    refused = small.client.post(f"/api/{name}")
    assert refused.status_code == 503 and refused.json() == {"detail": usage_guard.UNAVAILABLE} and small.ran == []


def test_reading_stays_open_and_a_marked_endpoint_is_guarded_for_every_method(small, monkeypatch):
    monkeypatch.setenv("GUARD_DAILY_WRITING", "1")
    assert small.client.get("/api/read").json() == {"ok": True} and usage_guard._memory.calls == 0
    assert [small.client.get("/api/spends").status_code for _ in range(2)] == [200, 429] and small.ran == ["spends"]


@pytest.mark.parametrize("scope", [{}, {"endpoint": None}])
@pytest.mark.parametrize("method", ["POST", "GET"])
def test_without_a_known_endpoint_nothing_is_let_through(scope, method):
    with pytest.raises(usage_guard.Refused) as refusal:
        usage_guard.routed_feature(SimpleNamespace(scope=scope, method=method))
    assert refusal.value.status == 503


def test_a_mark_names_one_known_feature():
    with pytest.raises(ValueError):
        usage_guard.spends("writting")

    @usage_guard.spends("writing")
    async def endpoint():
        pass
    with pytest.raises(ValueError):
        usage_guard.spends("cleanup")(endpoint)


# ---------- What came with the newer framework ----------

@pytest.mark.parametrize("path", SPENDING)
def test_a_path_with_a_line_break_at_its_end_is_no_operation(providers, path):
    """GHSA-r9ph-x68w-rx5r: the older router took it for the path without the line break."""
    assert ask("POST", path + "%0A", json=WRITE).status_code == 404 and providers.calls() == 0


def test_public_answers_stay_open_and_private(client):  # noqa: F811
    for path in READING:
        answer = client.get(path)
        assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store" and usage_guard._memory.calls == 0


@pytest.mark.parametrize("content_type", [None, "text/plain"])
def test_json_has_to_be_sent_as_json(writing, content_type):  # noqa: F811
    """Since FastAPI 0.132. A page of another website can send text without asking the browser first, but not JSON."""
    refused = ask("POST", "/api/generate", content=b'{"mode":"grammar","input":"a private sentence"}', headers={"Content-Type": content_type} if content_type else {})
    assert refused.status_code == 400 and "private" not in refused.text and writing.calls == []
    assert ask("POST", "/api/generate", content=b'{"mode":"grammar","input":"x"}', headers={"Content-Type": "application/json; charset=utf-8"}).status_code == 200


def test_the_clients_are_closed_when_the_application_stops(monkeypatch):
    closed = []

    class Client:
        def __init__(self, name):
            self.name = name

        async def close(self):
            closed.append(self.name)
    monkeypatch.setattr(server, "openai_client", Client("writing"))
    monkeypatch.setattr(openai_structured, "_client", Client("structured"))
    monkeypatch.setattr(transcription_provider, "_client", Client("speech"))
    with TestClient(server.app) as running:
        assert running.get("/api/").status_code == 200 and closed == []
    assert closed == ["writing", "structured", "speech"]


def test_a_request_that_is_given_up_frees_its_slot(writing, monkeypatch):  # noqa: F811
    """The person closes the page while the provider is working."""
    monkeypatch.setenv("GUARD_CONCURRENT_PER_CLIENT", "1")
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http", "path": "/api/generate", "raw_path": b"/api/generate", "query_string": b"",
             "root_path": "", "headers": [(b"host", b"writewise.test"), (b"content-type", b"application/json")], "client": ("203.0.113.7", 1), "server": ("writewise.test", 80)}

    async def scenario():
        started, body = asyncio.Event(), [{"type": "http.request", "body": b'{"mode":"grammar","input":"x"}', "more_body": False}]

        async def hold():
            started.set()
            await asyncio.sleep(30)

        async def receive():
            if body:
                return body.pop()
            await asyncio.sleep(30)

        async def send(message):
            pass
        writing.hold = hold
        task = asyncio.create_task(server.app(scope, receive, send))
        await asyncio.wait_for(started.wait(), 5)  # never, if the request is refused: then this test has to fail and not hang
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(scenario())
    writing.hold = None
    assert ask("POST", "/api/generate", json=WRITE).status_code == 200


# ---------- What Production installs ----------

def test_the_requirements_are_exact_and_not_older_than_the_fixes():
    lines = [line.strip() for line in (REPO / "api" / "requirements.txt").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    pins = dict(re.fullmatch(r"([a-z0-9-]+)==(\d+(?:\.\d+)+)", line).groups() for line in lines)
    assert len(pins) == len(lines)
    version = lambda text: tuple(map(int, text.split(".")))
    fixed = {"starlette": "1.11.2", "fastapi": "0.163.2", "anyio": "4.17.0", "httpx2": "2.18.4", "python-dotenv": "1.2.5", "opentelemetry-api": "1.45.2", "pydantic": "2.14.2", "truststore": "0.10.5", "h11": "0.16.0", "idna": "3.15"}
    assert {n for n, v in fixed.items() if version(pins[n]) < version(v)} == set()
