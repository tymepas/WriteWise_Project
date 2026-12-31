"""Limits on the endpoints that spend money: who may call them, how often, how many at once, and how many per day.

Every request to an AI endpoint passes protect() before the endpoint runs:

    POST /api/generate               writing
    POST /api/conversation/turn      conversation
    POST /api/dictation/transcribe   transcription
    POST /api/dictation/cleanup      cleanup

Which feature a request belongs to is written on the endpoint itself (@spends) and read from the endpoint the router chose.
It is never worked out from the address: request.url is put together from the Host header, which the caller writes, and an
address that was not recognised used to pass as "nothing to protect". Now whatever is not known is refused (routed_feature).

What is counted, all in the shared store (usage_store.py), so the numbers hold across every server instance:

- requests per client per minute and per day (the client is a salted hash of the address, never the address itself);
- requests per feature per day: the daily budget. With the fixed ceiling on what one request can cost (output tokens,
  seconds of audio), it bounds what a day can cost;
- requests running at the same time, in total and per client, as leases that expire by themselves.

A request is counted before it is sent to the provider, so a failed or timed-out request (which may still be billed)
counts too. Refused requests are counted as well.

Two ways to run a deployed server (Vercel, or WRITEWISE_DEPLOYED=1), both fail closed:

- Database-free (the chosen way). There is no store, so nothing above is counted by the application. Rate limiting is
  the platform firewall's and the cap on spending is the provider's hard spend limit; the application cannot see
  either. Conversation Studio therefore opens only when the owner declares both with
  GUARD_PLATFORM_CONTROLS=firewall,spend-limit AND gives it a key of its own (OPENAI_CONVERSATION_API_KEY) that is not
  the Writing Studio key, so that its spend limit is its own. Without the declaration, with a declaration that says
  anything else, without that key, or with count limits set that nothing would enforce, it answers 503. It never
  falls back to the Writing Studio key. Smart Dictation follows the same rule with a key of its own
  (OPENAI_DICTATION_API_KEY, different from both others, on every deployed server), and additionally needs its own
  switches (DICTATION_ENABLED, and DICTATION_ALLOW_REMOTE to answer anyone but this machine): see SECURITY.md.
- With the shared store (optional, dormant unless UPSTASH_REDIS_REST_URL and _TOKEN are set). Then the limits above
  are enforced, and:

Fail closed in both:
- with a store, Conversation Studio and Smart Dictation answer 503 unless that feature's daily budget is set;
- the demo flags (CONVERSATION_STUDIO_MOCK, DICTATION_MOCK) switch their feature off instead of serving demo data;
- if the store cannot be reached, or a limit setting is not a number, every guarded endpoint answers 503.
Writing Studio existed before these limits. Without a store it keeps working as before, behind the platform's own
firewall rule; with a store it is limited like the others. GUARD_REQUIRE_FOR_WRITING=1 makes the store mandatory for
it too.

Off a deployed server the same code runs against a store in memory, so that development and tests see the real
behaviour. That store is not a safeguard and is never used when deployed.
"""
import hashlib
import logging
import os
import time
from dataclasses import dataclass
from typing import Dict, Optional

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

import usage_store

logger = logging.getLogger(__name__)

# For the limits that are kept per path (request_security.py) and for the tests that compare them. Not used to recognise a request.
FEATURES = {
    "/api/generate": "writing",
    "/api/conversation/turn": "conversation",
    "/api/dictation/transcribe": "transcription",
    "/api/dictation/cleanup": "cleanup",
}
# Features that did not exist before these limits: they never run on a deployed server without them.
GUARDED_ONLY = ("conversation", "transcription", "cleanup")
# How long a concurrency lease lives if it is never given back: a little more than the request can take.
LEASE_SECONDS = {"writing": 300, "conversation": 180, "transcription": 120, "cleanup": 120}
DAILY_SETTING = {"writing": "GUARD_DAILY_WRITING", "conversation": "GUARD_DAILY_CONVERSATION",
                 "transcription": "GUARD_DAILY_TRANSCRIPTION", "cleanup": "GUARD_DAILY_CLEANUP"}
# Used on a deployed server when the store is set and the setting is not. Off a deployed server: no limit unless set.
DEPLOYED_DEFAULTS = {"GUARD_PER_MINUTE": 10, "GUARD_PER_DAY_PER_CLIENT": 300, "GUARD_CONCURRENT": 20,
                     "GUARD_CONCURRENT_PER_CLIENT": 2}
STORE_SETTINGS = (("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"), ("KV_REST_API_URL", "KV_REST_API_TOKEN"))
MOCK_SETTING = {"conversation": "CONVERSATION_STUDIO_MOCK", "transcription": "DICTATION_MOCK", "cleanup": "DICTATION_MOCK"}
# Database-free deployment: the owner's declaration that both platform controls are in place. Exactly these two names.
PLATFORM_SETTING, PLATFORM_CONTROLS = "GUARD_PLATFORM_CONTROLS", frozenset({"firewall", "spend-limit"})
KEY_SETTING, CONVERSATION_KEY_SETTING, DICTATION_KEY_SETTING = "OPENAI_API_KEY", "OPENAI_CONVERSATION_API_KEY", "OPENAI_DICTATION_API_KEY"
TRUE_VALUES = ("1", "true", "yes", "on")

UNAVAILABLE = "This feature is not available on this server."
TEMPORARILY_UNAVAILABLE = "WriteWise cannot take this request right now. Your text has not been changed. Please try again in a moment."
TOO_MANY = "Too many requests. Please wait a minute and try again."
TOO_MANY_TODAY = "You have reached today's limit for this server. Your text has not been changed. Please try again tomorrow."
BUSY = "WriteWise is busy right now. Please try again in a moment."
ONE_AT_A_TIME = "Another request of yours is still running. Please wait for it to finish."
BUDGET_SPENT = "This feature has reached its limit for today on this server. Your text has not been changed. Please try again tomorrow."

_memory = usage_store.MemoryStore()


class ConfigurationError(Exception):
    def __init__(self, name: str):
        self.name = name


class Refused(Exception):
    """A request that a limit turned away. Answered by refused_response()."""

    def __init__(self, status: int, detail: str, retry_after: Optional[int] = None, limit_reached: Optional[str] = None):
        self.status, self.detail, self.retry_after, self.limit_reached = status, detail, retry_after, limit_reached


async def refused_response(request: Request, refusal: Refused) -> JSONResponse:
    content = {"detail": refusal.detail}
    if refusal.limit_reached:
        # The dictation interface reads this field to show that the allowance is spent (as for the earlier per-process cap).
        content["limit_reached"] = refusal.limit_reached
    headers = {"Retry-After": str(refusal.retry_after)} if refusal.retry_after else None
    return JSONResponse(status_code=refusal.status, content=content, headers=headers)


@dataclass(frozen=True)
class Limits:
    per_minute: Optional[int]
    per_client_day: Optional[int]
    concurrent: Optional[int]
    concurrent_per_client: Optional[int]
    daily: Dict[str, Optional[int]]

    def any(self, feature: str) -> bool:
        return any(v is not None for v in (self.per_minute, self.per_client_day, self.concurrent, self.concurrent_per_client,
                                           self.daily.get(feature)))


def _flag(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in TRUE_VALUES


def deployed() -> bool:
    """True on Vercel (which sets VERCEL in every environment, previews included) and wherever the owner says so."""
    return bool((os.environ.get("VERCEL") or "").strip()) or _flag("WRITEWISE_DEPLOYED")


def _number(name: str, default: Optional[int]) -> Optional[int]:
    value = (os.environ.get(name) or "").strip()
    if not value:
        return default
    if not value.isdigit() or int(value) < 1:
        logger.error("Usage limit configuration error: %s must be a whole number of at least 1.", name)
        raise ConfigurationError(name)
    return int(value)


def store_settings() -> Optional[tuple]:
    for url_name, token_name in STORE_SETTINGS:
        url, token = (os.environ.get(url_name) or "").strip(), (os.environ.get(token_name) or "").strip()
        if url and token:
            return url, token
    return None


def limits() -> Limits:
    defaults = DEPLOYED_DEFAULTS if deployed() and store_settings() else {}
    return Limits(
        per_minute=_number("GUARD_PER_MINUTE", defaults.get("GUARD_PER_MINUTE")),
        per_client_day=_number("GUARD_PER_DAY_PER_CLIENT", defaults.get("GUARD_PER_DAY_PER_CLIENT")),
        concurrent=_number("GUARD_CONCURRENT", defaults.get("GUARD_CONCURRENT")),
        concurrent_per_client=_number("GUARD_CONCURRENT_PER_CLIENT", defaults.get("GUARD_CONCURRENT_PER_CLIENT")),
        daily={feature: _number(setting, None) for feature, setting in DAILY_SETTING.items()},
    )


def active_store():
    """The shared store when one is configured; nothing on a deployed server without one; memory everywhere else."""
    settings = store_settings()
    if settings:
        return usage_store.shared(*settings)
    return None if deployed() else _memory


def mock_requested(feature: str) -> bool:
    name = MOCK_SETTING.get(feature)
    return bool(name) and _flag(name)


def feature_problem(feature: str) -> Optional[str]:
    """Why a feature must stay switched off here, or None. Names a kind of problem, never a value."""
    try:
        current = limits()
    except ConfigurationError:
        return "limit_setting"
    if not deployed():
        return None
    if mock_requested(feature):
        return "demo_flag_on_a_deployed_server"
    if not store_settings():
        if feature in GUARDED_ONLY:
            return _database_free_problem(feature, current)
        return "no_shared_store" if _flag("GUARD_REQUIRE_FOR_WRITING") else None
    if feature in GUARDED_ONLY and current.daily.get(feature) is None:
        return "no_daily_budget"
    if feature in ("transcription", "cleanup") and not dictation_key():
        return "no_dictation_key"                # on every deployed server, with or without a store
    return None


def _value(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def platform_controls_declared() -> Optional[bool]:
    """None: nothing declared. True: exactly the two controls are named. False: the setting says something else."""
    declared = _value(PLATFORM_SETTING).lower()
    if not declared:
        return None
    return {part.strip() for part in declared.split(",")} == PLATFORM_CONTROLS


def _database_free_problem(feature: str, current: Limits) -> Optional[str]:
    """Why Conversation Studio or Smart Dictation stays closed on a deployed server without a store, or None."""
    declared = platform_controls_declared()
    if declared is None:
        return "no_shared_store"
    if not declared:
        logger.error("%s must be exactly \"firewall,spend-limit\": the owner's declaration that the platform firewall rule "
                     "and the provider's hard spend limit are in place.", PLATFORM_SETTING)
        return "platform_controls_setting"
    if current.any("conversation") or any(v is not None for v in current.daily.values()):
        # A count limit that is set looks like protection, but without a store nothing would enforce it.
        logger.error("GUARD_* count limits are set, but there is no shared store to enforce them. Remove them or add the store.")
        return "limits_set_without_a_store"
    if feature in ("transcription", "cleanup"):
        if not _value(DICTATION_KEY_SETTING):
            return "no_dictation_key"
        return None if dictation_key() else "dictation_key_is_another_features_key"
    own = _value(CONVERSATION_KEY_SETTING)
    if not own:
        return "no_conversation_key"
    if own == _value(KEY_SETTING):
        return "conversation_key_is_the_writing_key"
    return None


def conversation_key() -> str:
    """The key that Conversation Studio's client may use on this server, or "" when there is none. (Transcript cleanup
    shares that client.) On a deployed server without a shared store it has to be a key of its own, so that its spend
    limit is its own: the Writing Studio key is never used in its place there. Everywhere else its own key is used
    when set, and the shared key otherwise, as before."""
    own, shared = _value(CONVERSATION_KEY_SETTING), _value(KEY_SETTING)
    if deployed() and not store_settings():
        return own if own != shared else ""
    return own or shared


def dictation_key() -> str:
    """The key Smart Dictation may use here for transcription and for transcript cleanup, or "" when there is none.
    On every deployed server it has to be a key of its own (OPENAI_DICTATION_API_KEY), different from the Writing
    Studio key and from Conversation Studio's, so that what dictation spends has its own limit: neither of those keys
    is ever used in its place there. Off a deployed server its own key is used when set, and the shared key
    otherwise, as before."""
    own, others = _value(DICTATION_KEY_SETTING), (_value(KEY_SETTING), _value(CONVERSATION_KEY_SETTING))
    if deployed():
        return own if own not in others else ""
    return own or others[0]


def client_id(request: Request, day: str) -> str:
    """A salted hash of the caller's address. On Vercel the platform overwrites X-Forwarded-For with the real client
    address, so it cannot be forged there; anywhere else only the TCP peer is trusted."""
    address = ""
    if deployed():
        forwarded = request.headers.get("x-forwarded-for") or request.headers.get("x-real-ip") or ""
        address = forwarded.split(",")[0].strip()
    if not address:
        address = request.client.host if request.client else "unknown"
    return hashlib.sha256(f"writewise|{day}|{address}".encode("utf-8")).hexdigest()[:24]


def _seconds_to_midnight(now: float) -> int:
    return int(86400 - now % 86400) + 1


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_MARK = "usage_feature"


def spends(feature: str):
    """Marks an endpoint that can cause a paid request: @router.post(...) above, @usage_guard.spends("writing") below it."""
    if feature not in DAILY_SETTING:
        raise ValueError(f"Unknown feature: {feature}")

    def mark(endpoint):
        if getattr(endpoint, _MARK, feature) != feature:
            raise ValueError("An endpoint belongs to one feature only.")
        setattr(endpoint, _MARK, feature)
        return endpoint
    return mark


def routed_feature(request: Request) -> Optional[str]:
    """The feature of the endpoint that is about to run, or None for one that only reads and spends nothing. Refuses when that
    is not certain: no endpoint is known, the mark is not a feature, or an endpoint without a mark is called with a method that
    can do more than read."""
    endpoint = request.scope.get("endpoint")
    feature = getattr(endpoint, _MARK, None)
    if feature in DAILY_SETTING:
        return feature
    if endpoint is not None and feature is None and request.method in SAFE_METHODS:
        return None
    logger.error("Request refused: its endpoint is not marked with a feature. method=%s", request.method)
    raise Refused(503, UNAVAILABLE)


async def protect(request: Request):
    """FastAPI dependency for the whole API router. Does nothing for endpoints that only read and spend nothing."""
    feature = routed_feature(request)
    if feature is None:
        yield
        return

    problem = feature_problem(feature)
    if problem:
        logger.warning("Guarded request refused: feature=%s reason=%s", feature, problem)
        raise Refused(503, UNAVAILABLE)
    if mock_requested(feature):
        yield       # demo data off a deployed server: no provider is called, so there is nothing to limit
        return

    try:
        store, current = active_store(), limits()
    except (usage_store.StoreError, ConfigurationError) as error:
        logger.error("Usage limits not usable: feature=%s error=%s", feature, type(error).__name__)
        raise Refused(503, TEMPORARILY_UNAVAILABLE, retry_after=30)
    if store is None or not current.any(feature):
        yield       # Writing Studio without a store, or nothing configured off a deployed server
        return

    now = time.time()
    day = time.strftime("%Y%m%d", time.gmtime(now))
    # Unique among the requests that can hold a lease at the same time: the moment in nanoseconds and this request.
    client, request_id = client_id(request, day), f"{time.time_ns():x}-{id(request):x}"
    counters, meaning = [], []
    if current.per_minute is not None:
        counters.append((f"ww:m:{client}:{int(now // 60)}", 120)); meaning.append("minute")
    if current.per_client_day is not None:
        counters.append((f"ww:d:{client}:{day}", 2 * 86400)); meaning.append("client_day")
    if current.daily.get(feature) is not None:
        counters.append((f"ww:f:{feature}:{day}", 2 * 86400)); meaning.append("feature_day")
    leases, lease_meaning = [], []
    if current.concurrent is not None:
        leases.append(("ww:c:all", request_id, LEASE_SECONDS[feature])); lease_meaning.append("all")
    if current.concurrent_per_client is not None:
        leases.append((f"ww:c:{client}", request_id, LEASE_SECONDS[feature])); lease_meaning.append("client")
    held = [(key, member) for key, member, _ in leases]

    async def release():
        try:
            await store.leave(held)
        except Exception as error:      # the lease expires by itself; the request's own answer is not replaced
            logger.warning("Concurrency lease not returned: feature=%s error=%s", feature, type(error).__name__)

    try:
        counts, sizes = await store.enter(counters, leases)
    except usage_store.StoreError as error:
        logger.error("Usage store failed, request refused: feature=%s error=%s", feature, error)
        await release()
        raise Refused(503, TEMPORARILY_UNAVAILABLE, retry_after=30)

    seen, running = dict(zip(meaning, counts)), dict(zip(lease_meaning, sizes))
    refusal = None
    if "all" in running and running["all"] > current.concurrent:
        refusal = Refused(429, BUSY, retry_after=5)
    elif "client" in running and running["client"] > current.concurrent_per_client:
        refusal = Refused(429, ONE_AT_A_TIME, retry_after=5)
    elif "minute" in seen and seen["minute"] > current.per_minute:
        refusal = Refused(429, TOO_MANY, retry_after=int(60 - now % 60) + 1)
    elif "client_day" in seen and seen["client_day"] > current.per_client_day:
        refusal = Refused(429, TOO_MANY_TODAY, retry_after=_seconds_to_midnight(now))
    elif "feature_day" in seen and seen["feature_day"] > current.daily[feature]:
        refusal = Refused(429, BUDGET_SPENT, retry_after=_seconds_to_midnight(now),
                          limit_reached=feature if feature in ("transcription", "cleanup") else None)
    if refusal:
        logger.warning("Guarded request refused: feature=%s reason=%s", feature,
                       {BUSY: "concurrent", ONE_AT_A_TIME: "concurrent_client", TOO_MANY: "minute",
                        TOO_MANY_TODAY: "client_day", BUDGET_SPENT: "feature_day"}[refusal.detail])
        await release()
        raise refusal

    try:
        yield
    finally:
        await release()


def guard_state() -> dict:
    """For the startup log: which protections are in force. Names and booleans only."""
    try:
        current = limits()
        valid = True
    except ConfigurationError:
        current, valid = None, False
    dictation = _value(DICTATION_KEY_SETTING)
    return {"deployed": deployed(), "shared_store": bool(store_settings()), "limit_settings_valid": valid,
            "platform_controls_declared": platform_controls_declared(), "own_conversation_key": bool(_value(CONVERSATION_KEY_SETTING)),
            "own_dictation_key": bool(dictation),
            # Why Smart Dictation can be closed although a key is set: which other feature's key the dictation key repeats.
            # True or False only, from the comparison dictation_key() makes; never a value or anything derived from one.
            "dictation_key_same_as_writing_key": bool(dictation) and dictation == _value(KEY_SETTING),
            "dictation_key_same_as_conversation_key": bool(dictation) and dictation == _value(CONVERSATION_KEY_SETTING),
            "daily_budgets": sorted(f for f, v in (current.daily.items() if current else []) if v is not None)}
