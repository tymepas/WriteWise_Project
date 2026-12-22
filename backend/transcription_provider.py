"""OpenAI speech-to-text for Smart Dictation.

One job: send one recorded clip to /v1/audio/transcriptions and return the transcript text.

- The model comes from OPENAI_TRANSCRIPTION_MODEL, which must be set (gpt-transcribe recommended). It
  never comes from the client, and never from OPENAI_MODEL, the Writing Studio generation model.
- One request per upload: the client is created with max_retries=0 and a bounded timeout, so a
  failure is reported once instead of being billed again by an automatic retry.
- There is no fallback model. A model the key cannot use is a configuration error.
- Audio, transcripts and raw provider messages are never logged or returned.
"""
import logging
import os
import re
from typing import List, Optional, Tuple

import openai
from openai import AsyncOpenAI

import usage_guard

logger = logging.getLogger(__name__)

# The recommended value. It is not applied automatically: OPENAI_TRANSCRIPTION_MODEL must be set,
# so the model that is billed is always the one the operator wrote down.
RECOMMENDED_MODEL = "gpt-transcribe"
MODEL_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{2,60}$")
# Deprecated by OpenAI (shutdown 26 February 2027). A new integration must not start on them.
DEPRECATED_MODELS = frozenset({
    "whisper-1",
    "gpt-4o-transcribe",
    "gpt-4o-mini-transcribe",
    "gpt-4o-mini-transcribe-2025-12-15",
    "gpt-4o-transcribe-diarize",
})

# 90 seconds of compressed speech normally transcribes in a few seconds; 60 s is a generous bound.
TIMEOUT_SECONDS = 60
MAX_RETRIES = 0

NOT_CONFIGURED = "Smart Dictation is not configured yet: the transcription API key is missing on the server."
NO_MODEL = "Smart Dictation is not configured yet: no transcription model is set on the server."
MISCONFIGURED = "Smart Dictation is not configured correctly on the server."
LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}(?:-[a-z]{2})?$")
MAX_DETECTED_LANGUAGES = 4


class TranscriptionError(Exception):
    """A transcription failure with a status code and a message that is safe to show to users."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


_client: Optional[AsyncOpenAI] = None


def configured_model() -> str:
    model = (os.environ.get("OPENAI_TRANSCRIPTION_MODEL") or "").strip()
    if not model:
        raise TranscriptionError(503, NO_MODEL)
    if not MODEL_ID.match(model) or model in DEPRECATED_MODELS:
        logger.error("Transcription configuration error: OPENAI_TRANSCRIPTION_MODEL is not an accepted model id.")
        raise TranscriptionError(500, MISCONFIGURED)
    return model


def has_credentials() -> bool:
    return bool(usage_guard.dictation_key())


def get_client() -> AsyncOpenAI:
    """A client used only for transcription, separate from Writing Studio's (which retries once). Its key is Smart
    Dictation's own (OPENAI_DICTATION_API_KEY); on a deployed server no other feature's key is ever used instead
    (usage_guard.dictation_key)."""
    global _client
    api_key = usage_guard.dictation_key()
    if not api_key:
        raise TranscriptionError(503, NOT_CONFIGURED)
    if _client is None:
        _client = AsyncOpenAI(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES)
        # The model name is not a secret; logging it lets the operator see what will be billed.
        logger.info("Smart Dictation transcription client ready: model=%s timeout=%ss retries=%d",
                    configured_model(), TIMEOUT_SECONDS, MAX_RETRIES)
    return _client


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


def _log_error(e: Exception, audio_bytes: int) -> None:
    logger.error(
        "Transcription error: type=%s status=%s request_id=%s audio_bytes=%d",
        type(e).__name__, getattr(e, "status_code", None), getattr(e, "request_id", None), audio_bytes,
    )


def _detected_languages(result) -> List[str]:
    raw = getattr(result, "languages", None)
    if raw is None:
        raw = (getattr(result, "model_extra", None) or {}).get("languages")
    codes = []
    for item in raw if isinstance(raw, list) else []:
        code = item.get("code") if isinstance(item, dict) else getattr(item, "code", None)
        if isinstance(code, str) and LANGUAGE_CODE.match(code.lower()) and code.lower() not in codes:
            codes.append(code.lower())
    return codes[:MAX_DETECTED_LANGUAGES]


async def transcribe(audio: bytes, *, filename: str, mime_type: str,
                     languages: Optional[List[str]]) -> Tuple[str, List[str]]:
    """Transcribe one clip. Returns (text, detected language codes) or raises TranscriptionError."""
    model = configured_model()
    client = get_client()
    request = {
        "model": model,
        "file": (filename, audio, mime_type),
        "response_format": "json",
    }
    # gpt-transcribe takes a list of ISO 639-1 hints; omitting it lets the model detect the language.
    # Nothing is translated: transcription keeps the language that was spoken.
    if languages:
        request["languages"] = languages

    try:
        result = await client.audio.transcriptions.create(**request)
    except openai.AuthenticationError as e:
        _log_error(e, len(audio))
        raise TranscriptionError(500, "The transcription service rejected the server's credentials.")
    except (openai.PermissionDeniedError, openai.NotFoundError) as e:
        # For example, the configured model is not available to this key. No other model is tried.
        _log_error(e, len(audio))
        raise TranscriptionError(500, MISCONFIGURED)
    except openai.RateLimitError as e:
        _log_error(e, len(audio))
        raise TranscriptionError(429, "Transcription is busy right now. Please try again in a moment.")
    except (openai.BadRequestError, openai.UnprocessableEntityError) as e:
        _log_error(e, len(audio))
        raise TranscriptionError(422, "The recording could not be transcribed. It may be too short, silent "
                                      "or in a format the service does not accept.")
    except openai.APITimeoutError as e:
        _log_error(e, len(audio))
        raise TranscriptionError(504, "Transcription took too long. Please try again.")
    except openai.APIConnectionError as e:
        _log_error(e, len(audio))
        raise TranscriptionError(503, "Could not reach the transcription service. Please try again.")
    except openai.APIStatusError as e:
        _log_error(e, len(audio))
        raise TranscriptionError(502, "The transcription service had a problem. Please try again.")

    text = getattr(result, "text", None)
    if not isinstance(text, str):
        logger.warning("Transcription response had no text field: audio_bytes=%d", len(audio))
        raise TranscriptionError(502, "The transcription service returned an unexpected response. Please try again.")
    return text, _detected_languages(result)
