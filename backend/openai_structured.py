"""OpenAI structured responses for Conversation Studio and Smart Dictation cleanup.

One job: send a server-built instruction and one user message to the Responses API with a strict
JSON schema, and return the parsed JSON object. Writing Studio (server.py) and transcription
(transcription_provider.py) keep their own clients and are not routed through here.

- The model is always passed in explicitly by the feature; there is no default and no substitution.
- Requests are stateless: store=False, no previous_response_id, no tools. The browser keeps the
  session and resends it each turn, as before.
- Everything that can go wrong becomes a ProviderError with a status code and a message that is
  safe to show to users. Raw provider errors and user text are never logged or returned.
- There is no fallback to another provider or model: a failure is reported as a failure.
- Usage (models, token counts, latency) is logged without any content.

Replaced anthropic_provider.py in Phase 3 (December 2026). The error messages and status codes
were kept, so the frontend and the business-rule validation did not change.
"""
import json
import logging
import os
import re
import time
from typing import Optional

import openai
from openai import AsyncOpenAI

import usage_guard

logger = logging.getLogger(__name__)

# OpenAI model ids are lowercase letters, digits, dots and dashes. A claude-... value is a stale
# setting from before the migration and is rejected rather than sent to OpenAI.
MODEL_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{2,60}$")
REASONING_EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")

# Per-feature callers pass their own timeout and retry count through with_options().
DEFAULT_TIMEOUT_SECONDS = 60

UNEXPECTED_RESPONSE = "The AI service returned an unexpected response. Please try again."
NOT_CONFIGURED = "The AI service is not configured yet: the OpenAI API key is missing on the server."
MISCONFIGURED = "The AI service is not configured correctly."

# Read only to warn that they are no longer used. Their values are never read or logged.
OBSOLETE_SETTINGS = ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ANTHROPIC_EFFORT", "ANTHROPIC_BASE_URL",
                     "ANTHROPIC_AUTH_TOKEN", "DICTATION_CLEANUP_MODEL")


class ProviderError(Exception):
    """A provider failure with a status code and a message that is safe to show to users."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def valid_model_id(model: str) -> bool:
    return bool(MODEL_ID.match(model)) and not model.startswith("claude")


def has_credentials() -> bool:
    return bool(usage_guard.conversation_key())


def obsolete_settings_present() -> list:
    """Names (never values) of pre-migration settings that are still set. They are ignored."""
    return [name for name in OBSOLETE_SETTINGS if (os.environ.get(name) or "").strip()]


def warn_obsolete_settings() -> None:
    names = obsolete_settings_present()
    if names:
        logger.warning("Ignoring settings that are no longer used (the app now uses OpenAI only): %s. "
                       "Remove them from the environment.", ", ".join(names))


# Created on first use so the server starts (and reports a clear error) without a key.
_client: Optional[AsyncOpenAI] = None


def feature_key(feature: str) -> str:
    """The key a structured call is made with: Smart Dictation's own for transcript cleanup, Conversation Studio's
    for everything else. "" when that feature has no key it may use here (usage_guard)."""
    return usage_guard.dictation_key() if feature.startswith("dictation") else usage_guard.conversation_key()


def get_client(api_key: Optional[str] = None) -> AsyncOpenAI:
    """The one connection for structured calls. Keys are read on the server only. Every call names its own key
    (generate_json), so which key built the connection does not matter; where a feature's own key is required, no
    other feature's key is ever used instead (usage_guard.conversation_key, usage_guard.dictation_key)."""
    global _client
    api_key = api_key or usage_guard.conversation_key()
    if not api_key:
        raise ProviderError(503, NOT_CONFIGURED)
    if _client is None:
        _client = AsyncOpenAI(api_key=api_key, timeout=DEFAULT_TIMEOUT_SECONDS, max_retries=0)
    return _client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


def _log_error(feature: str, e: Exception, context_chars: int) -> None:
    # Enough to debug in production, without the user's text or the provider's message.
    logger.error(
        "OpenAI error: feature=%s type=%s status=%s request_id=%s context_chars=%d",
        feature, type(e).__name__, getattr(e, "status_code", None), getattr(e, "request_id", None), context_chars,
    )


def _field(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def usage_summary(response) -> dict:
    """Token counts the provider reported. Missing values are None, never guessed."""
    usage = _field(response, "usage")
    input_details = _field(usage, "input_tokens_details")
    output_details = _field(usage, "output_tokens_details")
    return {
        "provider_model": _field(response, "model"),
        "input_tokens": _field(usage, "input_tokens"),
        "output_tokens": _field(usage, "output_tokens"),
        "cached_tokens": _field(input_details, "cached_tokens"),
        "reasoning_tokens": _field(output_details, "reasoning_tokens"),
    }


def _output_parts(response):
    """(text parts, refused) from the message items of a response. Reasoning items are skipped."""
    texts, refused = [], False
    for item in _field(response, "output") or []:
        if _field(item, "type") != "message":
            continue
        for part in _field(item, "content") or []:
            kind = _field(part, "type")
            if kind == "refusal":
                refused = True
            elif kind == "output_text" and isinstance(_field(part, "text"), str):
                texts.append(_field(part, "text"))
    return texts, refused


async def generate_json(
    *,
    feature: str,
    model: str,
    instructions: str,
    user_content: str,
    schema: dict,
    schema_name: str,
    max_output_tokens: int,
    timeout: float,
    max_retries: int,
    reasoning_effort: Optional[str] = None,
) -> dict:
    """One Responses API call constrained to `schema` (strict). Returns the parsed JSON object or
    raises ProviderError. `feature` only labels the logs."""
    api_key = feature_key(feature)
    if not api_key:
        raise ProviderError(503, NOT_CONFIGURED)
    client = get_client(api_key).with_options(api_key=api_key, timeout=timeout, max_retries=max_retries)
    context_chars = len(user_content)
    request = {
        "model": model,
        "instructions": instructions,
        "input": [{"role": "user", "content": user_content}],
        "text": {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": True}},
        "max_output_tokens": max_output_tokens,
        # Stateless: no stored response object and no previous_response_id. This does not mean the
        # provider keeps nothing; its own retention policies still apply.
        "store": False,
    }
    if reasoning_effort:
        request["reasoning"] = {"effort": reasoning_effort}

    started = time.monotonic()
    try:
        response = await client.responses.create(**request)
    except openai.AuthenticationError as e:
        _log_error(feature, e, context_chars)
        raise ProviderError(500, "The AI service rejected the server's credentials.")
    except (openai.PermissionDeniedError, openai.NotFoundError) as e:
        # For example, the configured model is not available to this API key. No other model is tried.
        _log_error(feature, e, context_chars)
        raise ProviderError(500, MISCONFIGURED)
    except openai.RateLimitError as e:
        _log_error(feature, e, context_chars)
        raise ProviderError(429, "WriteWise is busy right now. Please try again in a moment.")
    except (openai.BadRequestError, openai.UnprocessableEntityError) as e:
        # Includes a schema or parameter the model does not accept.
        _log_error(feature, e, context_chars)
        raise ProviderError(502, "The AI service could not process this request.")
    except openai.APIStatusError as e:
        _log_error(feature, e, context_chars)
        if getattr(e, "status_code", None) == 503:
            raise ProviderError(503, "The AI service is overloaded right now. Please try again in a moment.")
        raise ProviderError(502, "The AI service had a problem. Please try again.")
    except openai.APITimeoutError as e:
        _log_error(feature, e, context_chars)
        raise ProviderError(504, "The AI service took too long to respond. Please try again.")
    except openai.APIConnectionError as e:
        _log_error(feature, e, context_chars)
        raise ProviderError(503, "Could not reach the AI service. Please try again.")
    latency_ms = int((time.monotonic() - started) * 1000)

    usage = usage_summary(response)
    status = _field(response, "status")
    logger.info(
        "OpenAI usage: feature=%s requested_model=%s provider_model=%s status=%s input_tokens=%s "
        "output_tokens=%s cached_tokens=%s reasoning_tokens=%s latency_ms=%d context_chars=%d",
        feature, model, usage["provider_model"], status, usage["input_tokens"], usage["output_tokens"],
        usage["cached_tokens"], usage["reasoning_tokens"], latency_ms, context_chars,
    )

    if status == "incomplete":
        reason = _field(_field(response, "incomplete_details"), "reason")
        logger.warning("OpenAI response incomplete: feature=%s reason=%s", feature, reason)
        if reason == "max_output_tokens":
            # A cut-off answer is not valid JSON, so it is never shown as a result.
            raise ProviderError(422, "The response was too long to generate in full. "
                                     "Try a shorter message or a simpler instruction.")
        if reason == "content_filter":
            raise ProviderError(422, "This text could not be processed by the AI service. Please try different text.")
        raise ProviderError(502, UNEXPECTED_RESPONSE)

    texts, refused = _output_parts(response)
    if refused:
        logger.warning("OpenAI refusal: feature=%s context_chars=%d", feature, context_chars)
        raise ProviderError(422, "The AI service declined to work on this message. "
                                 "Try rephrasing it or removing sensitive details.")
    if status != "completed":
        logger.warning("OpenAI unexpected status=%s feature=%s", status, feature)
        raise ProviderError(502, UNEXPECTED_RESPONSE)

    text = "".join(texts)
    try:
        data = json.loads(text) if text.strip() else None
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        logger.warning("OpenAI response was not a JSON object: feature=%s context_chars=%d", feature, context_chars)
        raise ProviderError(502, UNEXPECTED_RESPONSE)
    return data
