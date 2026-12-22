"""Protections that apply to every request, whatever the feature: how large a request may be, how long it may run,
which headers every answer carries, which other websites may call the API, and what may appear in a log.

Nothing here knows about a user's text. The middleware is plain ASGI, so it needs no further package.
"""
import asyncio
import json
import logging
import os
import re

from secret_redaction import redact_secrets

logger = logging.getLogger(__name__)

# ---------- Request size ----------
# The fields have their own limits in characters. These are the limits in bytes of the whole request, checked before
# anything is parsed: a JSON text may spend up to 12 bytes on one character, and the audio limit is the recorder's.
MAX_BODY_BYTES = {
    "/api/generate": 256_000,
    "/api/conversation/turn": 600_000,
    "/api/dictation/cleanup": 96_000,
    # A little above the recorder's own limit (dictation.MAX_AUDIO_BYTES), whose clearer message answers first.
    "/api/dictation/transcribe": 3_100_000,
}
DEFAULT_MAX_BODY_BYTES = 16_000
TOO_LARGE = "The request is too large."

# ---------- Request time ----------
# One request may not run longer than this, retries included, so that it ends with a clear answer before a serverless
# platform would cut it off (300 seconds on the plan in use; see SECURITY.md). Seconds.
MAX_SECONDS = {
    "/api/generate": 240,
    "/api/conversation/turn": 150,
    "/api/dictation/transcribe": 90,
    "/api/dictation/cleanup": 90,
}
DEFAULT_MAX_SECONDS = 30
TOOK_TOO_LONG = "This took too long and was stopped. Your text has not been changed. Please try again."

# ---------- Headers on every API answer ----------
API_HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"cache-control", b"no-store"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
    # An API answer is data, never a page: nothing in it may load or run anything, and nothing may frame it.
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
)


def _json(status: int, detail: str) -> list:
    body = json.dumps({"detail": detail}).encode("utf-8")
    return [
        {"type": "http.response.start", "status": status,
         "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]},
        {"type": "http.response.body", "body": body},
    ]


class RequestSecurity:
    """Size limit, time limit and response headers for every HTTP request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        limit = MAX_BODY_BYTES.get(path, DEFAULT_MAX_BODY_BYTES)
        seconds = MAX_SECONDS.get(path, DEFAULT_MAX_SECONDS)
        state = {"started": False, "replaced": False, "received": 0}

        async def guarded_send(message):
            if state["replaced"]:
                return                          # the application's own answer to a request that was cut short
            if message["type"] == "http.response.start":
                state["started"] = True
                present = {name.lower() for name, _ in message.get("headers", [])}
                message = {**message, "headers": list(message.get("headers", [])) + [h for h in API_HEADERS if h[0] not in present]}
            await send(message)

        async def answer(status: int, detail: str):
            if state["started"]:
                return                          # too late to change the answer
            state["replaced"] = True
            for message in _json(status, detail):
                if message["type"] == "http.response.start":
                    message["headers"] += list(API_HEADERS)
                await send(message)

        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None:
            if not declared.isdigit():
                await answer(400, "The request has an invalid length.")
                return
            if int(declared) > limit:
                await answer(413, TOO_LARGE)
                return

        async def guarded_receive():
            message = await receive()
            if message["type"] == "http.request":
                state["received"] += len(message.get("body", b""))
                if state["received"] > limit:
                    # A body without a declared length that grows past the limit: stop reading it and answer 413.
                    await answer(413, TOO_LARGE)
                    return {"type": "http.disconnect"}
            return message

        try:
            await asyncio.wait_for(self.app(scope, guarded_receive, guarded_send), timeout=seconds)
        except asyncio.TimeoutError:
            logger.warning("Request stopped at its time limit: path=%s seconds=%s", path, seconds)
            await answer(504, TOOK_TOO_LONG)
        except Exception:
            if not state["replaced"]:
                raise                           # not ours: the application's own error handling applies


# ---------- Which other websites may call the API ----------

LOCAL_ORIGINS = r"^http://(localhost|127\.0\.0\.1)(:\d{1,5})?$"
ORIGIN = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?$")


def cors_options(deployed: bool) -> dict:
    """Arguments for the CORS middleware.

    The application and its API share one origin when deployed, so no other website needs access. CORS_ORIGINS adds
    exact origins. "*" is never accepted. Unset: no cross-origin access when deployed; local pages only otherwise
    (the development server runs on another port). No cookies or credentials are ever involved.
    """
    listed, rejected = [], []
    for item in (os.environ.get("CORS_ORIGINS") or "").split(","):
        item = item.strip().rstrip("/")
        if not item:
            continue
        (listed if ORIGIN.fullmatch(item) else rejected).append(item)
    if rejected:
        logger.error("CORS_ORIGINS holds %d entr%s that are not exact origins (\"*\" is not accepted); ignored.",
                     len(rejected), "y" if len(rejected) == 1 else "ies")
    options = {"allow_origins": listed, "allow_credentials": False, "allow_methods": ["GET", "POST"],
               "allow_headers": ["Content-Type"], "max_age": 600}
    if not listed and not deployed:
        options["allow_origin_regex"] = LOCAL_ORIGINS
    return options


# ---------- What may appear in a log ----------

_installed = False


def _safe_trace(exc_info) -> str:
    """Where an error happened and of what kind. Never its message: an exception's text can quote a user's words."""
    kind, _, tb = exc_info if isinstance(exc_info, tuple) else (type(exc_info), exc_info, exc_info.__traceback__)
    frames = []
    while tb is not None and len(frames) < 200:
        code = tb.tb_frame.f_code
        frames.append(f"{code.co_filename.replace(chr(92), '/').rsplit('/', 1)[-1]}:{tb.tb_lineno} {code.co_name}")
        tb = tb.tb_next
    where = " < ".join(reversed(frames[-6:]))
    return f"[error={getattr(kind, '__name__', 'Exception')} at {where or 'unknown'}]"


def install_safe_logging() -> None:
    """Every log record of this process, whoever writes it: the message is built once, obvious secrets in it are
    replaced, and a traceback is reduced to the kind of error and the places in the code. Idempotent."""
    global _installed
    if _installed:
        return
    _installed = True
    previous = logging.getLogRecordFactory()

    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        if record.exc_info:
            trace = _safe_trace(record.exc_info) if record.exc_info is not True else "[error]"
            message = f"{message} {trace}"
            record.exc_info, record.exc_text = None, None
        record.stack_info = None
        record.msg, record.args = redact_secrets(message)[0], None
        return record

    logging.setLogRecordFactory(factory)
