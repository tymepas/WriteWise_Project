"""Smart Dictation API: availability, recorded-audio transcription and optional transcript cleanup.

    GET  /api/dictation/status       what the browser may offer (no credentials or settings exposed)
    POST /api/dictation/transcribe   raw audio body, Content-Type = the recording's MIME type
    POST /api/dictation/cleanup      {"transcript": "..."} -> proposed cleanup for the user to review

Off by default. Paid providers are only used when DICTATION_ENABLED is on, DICTATION_MOCK is off, the
credentials exist, and the request passes the access gate below. Audio is held in memory for the one
request and never written to disk or logged; transcripts are never logged.

Access gate: this phase has no authentication, rate limiting or spending controls, so live (paid)
dictation only answers requests that are local in every respect (see local_request_problem).
DICTATION_ALLOW_REMOTE=1 lifts that, and must only be set once those production controls exist.
On Vercel (VERCEL is set) no request counts as local. The gate is a development safeguard, not
authentication: anything running on this machine can still use it.

Request caps: DICTATION_MAX_TRANSCRIPTIONS and DICTATION_MAX_CLEANUPS, when set, limit how many live
provider requests this server process will make. The counts live in memory and reset when the
process restarts; they are a per-session guard, not a persistent spending cap.
"""
import ipaddress
import logging
import os
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

import audio_validation
import openai_structured
import transcript_cleanup
import transcription_provider
import usage_guard
from openai_structured import ProviderError
from transcription_provider import TranscriptionError

logger = logging.getLogger(__name__)
router = APIRouter()

# ---------- Limits ----------

# 3 MB keeps a raw (not base64) upload well inside Vercel's 4.5 MB function request body limit.
# 90 s of Opus speech at the 64 kbit/s the browser is asked for is about 0.7 MB.
MAX_AUDIO_BYTES = 3_000_000
# Enforced by the browser only. The server cannot measure duration without decoding the audio,
# which this phase deliberately does not do; MAX_AUDIO_BYTES is the server-side bound.
MAX_RECORDING_SECONDS = 90
# The browser stops at the limit; the last chunk and rounding may run slightly past it.
RECORDING_GRACE_SECONDS = 5
MAX_TRANSCRIPT_CHARS = transcript_cleanup.MAX_TRANSCRIPT_CHARS

# Recording MIME type -> (file name sent to the provider, container check).
AUDIO_TYPES = {
    "audio/webm": ("recording.webm", "webm"),
    "audio/ogg": ("recording.ogg", "ogg"),
    "audio/mp4": ("recording.mp4", "mp4"),
    "audio/m4a": ("recording.m4a", "mp4"),
    "audio/x-m4a": ("recording.m4a", "mp4"),
    "audio/mpeg": ("recording.mp3", "mp3"),
    "audio/wav": ("recording.wav", "wav"),
    "audio/x-wav": ("recording.wav", "wav"),
    "audio/wave": ("recording.wav", "wav"),
    "audio/flac": ("recording.flac", "flac"),
}

# Language choice in the UI -> gpt-transcribe "languages" hint (ISO 639-1). None lets the model detect.
LANGUAGES = {
    "auto": None,
    "en": ["en"],
    "hi": ["hi"],
    # Experimental: both hints, so code-switched speech is not forced into one language.
    "hi-en": ["hi", "en"],
}

DISABLED = "Smart Dictation is not enabled on this server."
RECORDING_TOO_LONG = (f"The recording is longer than {MAX_RECORDING_SECONDS} seconds and was not transcribed. "
                      "Record a shorter clip.")
RECORDING_NOT_MEASURABLE = ("This recording is in a form WriteWise cannot check, so it was not transcribed. "
                            "Record again in a current version of Chrome, Edge, Firefox or Safari.")
MISCONFIGURED = "Smart Dictation is not configured correctly on the server."
LOCAL_ONLY = ("Smart Dictation is limited to local use on this server until access controls are in place.")
CLEANUP_DISABLED = "Transcript cleanup is not enabled on this server. You can still edit the transcript yourself."
LIMIT_REACHED = ("The live {what} limit for this server session has been reached, so nothing was sent. "
                 "Your text has not changed.")
TRANSCRIPT_TOO_LONG = (f"The transcript is longer than WriteWise can review at once (more than {MAX_TRANSCRIPT_CHARS:,} "
                       "characters), so none of it was used and nothing was inserted. Record a shorter clip.")

TRUE_VALUES = ("1", "true", "yes", "on")
FALSE_VALUES = ("", "0", "false", "no", "off")

# A browser on this machine never sends these. A proxy, tunnel or load balancer does, so their
# presence means the request did not come straight from a local client.
FORWARDING_HEADERS = (
    "forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "x-client-ip",
    "true-client-ip", "cf-connecting-ip", "fastly-client-ip", "x-cluster-client-ip", "x-original-forwarded-for",
)
LOCAL_HOSTNAMES = frozenset({"localhost", "127.0.0.1", "::1"})


class ConfigurationError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    enabled: bool
    mock: bool
    cleanup_enabled: bool
    allow_remote: bool
    max_transcriptions: Optional[int]
    max_cleanups: Optional[int]


def _flag(name: str) -> bool:
    value = (os.environ.get(name) or "").strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    logger.error("Dictation configuration error: %s must be 1/0, true/false, yes/no or on/off.", name)
    raise ConfigurationError(name)


def _count(name: str) -> Optional[int]:
    """An optional non-negative request cap. Unset means no cap."""
    value = (os.environ.get(name) or "").strip()
    if not value:
        return None
    if not value.isdigit():
        logger.error("Dictation configuration error: %s must be a whole number of requests.", name)
        raise ConfigurationError(name)
    return int(value)


def settings() -> Settings:
    return Settings(
        enabled=_flag("DICTATION_ENABLED"),
        mock=_flag("DICTATION_MOCK"),
        cleanup_enabled=_flag("DICTATION_CLEANUP_ENABLED"),
        allow_remote=_flag("DICTATION_ALLOW_REMOTE"),
        max_transcriptions=_count("DICTATION_MAX_TRANSCRIPTIONS"),
        max_cleanups=_count("DICTATION_MAX_CLEANUPS"),
    )


# ---------- Local-only access gate ----------

def _hostname(authority: str) -> str:
    """The host part of a Host header, without the port ("[::1]:8002" -> "::1")."""
    try:
        return (urlsplit(f"//{authority.strip()}").hostname or "").lower()
    except ValueError:
        return ""


def _local_origin(origin: str) -> bool:
    try:
        parts = urlsplit(origin.strip())
        return parts.scheme in ("http", "https") and (parts.hostname or "").lower() in LOCAL_HOSTNAMES
    except ValueError:
        return False


def local_request_problem(request: Request) -> Optional[str]:
    """Why a request does not count as local, or None. Every condition must hold:

    - not running on Vercel;
    - the TCP peer is a loopback address;
    - no proxy or forwarding headers (uvicorn trusts X-Forwarded-For from loopback peers by default,
      so a local tunnel or proxy could otherwise relay remote traffic as "local");
    - the Host header names this machine (blocks DNS-rebinding pages that resolve to 127.0.0.1);
    - an Origin header, if the browser sent one, is a local page (blocks other websites driving the
      user's browser to spend credits). Origin only narrows access; it is never treated as proof.
    """
    if os.environ.get("VERCEL"):
        return "vercel"
    peer = request.client.host if request.client else ""
    try:
        if not ipaddress.ip_address(peer).is_loopback:
            return "peer"
    except ValueError:
        return "peer"
    if any(name in request.headers for name in FORWARDING_HEADERS):
        return "forwarded"
    if _hostname(request.headers.get("host", "")) not in LOCAL_HOSTNAMES:
        return "host"
    origin = request.headers.get("origin")
    if origin is not None and not _local_origin(origin):
        return "origin"
    return None


_remote_warning_logged = False


def _live_allowed(cfg: Settings, request: Request) -> bool:
    global _remote_warning_logged
    if cfg.mock:
        return True
    problem = local_request_problem(request)
    if problem is None:
        return True
    if cfg.allow_remote:
        if not _remote_warning_logged:
            _remote_warning_logged = True
            logger.warning("DICTATION_ALLOW_REMOTE is on: paid dictation is open to any client that can reach "
                           "this server. It has no authentication or abuse protection.")
        return True
    return False


# ---------- Readiness and request caps ----------

# Live provider requests made by this process (not persisted; reset on restart).
_usage = {"transcriptions": 0, "cleanups": 0}


def _within(kind: str, limit: Optional[int]) -> bool:
    return limit is None or _usage[kind] < limit


class LimitReached(Exception):
    """This process's request cap for one operation is spent. Not retryable until the server restarts."""

    def __init__(self, what: str):
        super().__init__(what)
        self.what = what


def limit_response(what: str) -> JSONResponse:
    """429 with a machine-readable "limit_reached" field, so the browser can tell a spent session cap
    (permanent for this server process) from a provider rate limit (worth retrying later). Provider
    rate limits are plain 429s without this field."""
    return JSONResponse(status_code=429, content={"detail": LIMIT_REACHED.format(what=what), "limit_reached": what})


def _reserve(kind: str, limit: Optional[int], what: str) -> None:
    """Counts a live request just before it is sent. No await happens between check and increment."""
    if not _within(kind, limit):
        logger.warning("Dictation request cap reached: kind=%s limit=%s", kind, limit)
        raise LimitReached(what)
    _usage[kind] += 1


def _transcription_ready(cfg: Settings) -> bool:
    if cfg.mock:
        return True
    try:
        transcription_provider.configured_model()
    except TranscriptionError:
        return False
    return transcription_provider.has_credentials() and _within("transcriptions", cfg.max_transcriptions)


def _cleanup_ready(cfg: Settings) -> bool:
    if not cfg.cleanup_enabled:
        return False
    if cfg.mock:
        return True
    try:
        transcript_cleanup.configured_model()
    except ProviderError:
        return False
    return bool(usage_guard.dictation_key()) and _within("cleanups", cfg.max_cleanups)


def _require(request: Request, *, cleanup: bool = False) -> Settings:
    try:
        cfg = settings()
    except ConfigurationError:
        raise HTTPException(status_code=500, detail=MISCONFIGURED)
    if not cfg.enabled:
        raise HTTPException(status_code=503, detail=DISABLED)
    if cleanup and not cfg.cleanup_enabled:
        raise HTTPException(status_code=503, detail=CLEANUP_DISABLED)
    # On a deployed server dictation runs only with shared limits and a daily budget, and never with demo data.
    problem = usage_guard.feature_problem("cleanup" if cleanup else "transcription")
    if problem:
        logger.warning("Dictation request refused: reason=%s", problem)
        raise HTTPException(status_code=503, detail=DISABLED)
    if not _live_allowed(cfg, request):
        logger.warning("Live dictation request refused by the local-only gate: reason=%s",
                       local_request_problem(request))
        raise HTTPException(status_code=403, detail=LOCAL_ONLY)
    return cfg


# ---------- Status ----------

class DictationStatus(BaseModel):
    available: bool
    cleanup_available: bool
    mock: bool
    max_audio_bytes: int = MAX_AUDIO_BYTES
    max_seconds: int = MAX_RECORDING_SECONDS
    max_transcript_chars: int = MAX_TRANSCRIPT_CHARS
    languages: List[str] = list(LANGUAGES)


@router.get("/dictation/status", response_model=DictationStatus)
async def dictation_status(request: Request):
    """Only booleans and limits. No key, model name or provider detail is exposed."""
    try:
        cfg = settings()
    except ConfigurationError:
        return DictationStatus(available=False, cleanup_available=False, mock=False)
    allowed = cfg.enabled and _live_allowed(cfg, request)
    # Transcription and cleanup are independent: a spent transcription cap or a missing OpenAI key
    # must not switch cleanup off (and the reverse). Each still has its own readiness and cap.
    # Neither is offered where the deployment's own safeguards are missing (usage_guard.feature_problem).
    transcription = allowed and usage_guard.feature_problem("transcription") is None and _transcription_ready(cfg)
    cleanup = allowed and usage_guard.feature_problem("cleanup") is None and _cleanup_ready(cfg)
    return DictationStatus(available=transcription, cleanup_available=cleanup, mock=(transcription or cleanup) and cfg.mock)


# ---------- Transcription ----------

class TranscriptionResponse(BaseModel):
    transcript: str
    language: str
    detected_languages: List[str] = []
    mock: bool = False


def sniff_container(data: bytes) -> Optional[str]:
    """The container the bytes actually start with. MIME types and file names are untrusted."""
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "webm"
    if data[:4] == b"OggS":
        return "ogg"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "mp4"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    if data[:4] == b"fLaC":
        return "flac"
    if data[:3] == b"ID3" or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return "mp3"
    return None


async def read_bounded(request: Request, limit: int) -> bytes:
    """Read the body, stopping as soon as it passes `limit`. Content-Length is checked but not trusted."""
    declared = request.headers.get("content-length")
    if declared is not None:
        if not declared.strip().isdigit():
            raise HTTPException(status_code=400, detail="The upload has an invalid length.")
        if int(declared) > limit:
            raise HTTPException(status_code=413, detail=_too_large())
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > limit:
            raise HTTPException(status_code=413, detail=_too_large())
    return bytes(body)


def _too_large() -> str:
    return (f"The recording is too large to transcribe (the limit is {MAX_AUDIO_BYTES / 1_000_000:.0f} MB). "
            "Record a shorter clip.")


@router.post("/dictation/transcribe", response_model=TranscriptionResponse)
@usage_guard.spends("transcription")
async def dictation_transcribe(request: Request, language: str = "auto"):
    cfg = _require(request)
    if not cfg.mock:
        # Configuration problems and an exhausted cap are reported before the upload is read.
        try:
            transcription_provider.configured_model()
            transcription_provider.get_client()
        except TranscriptionError as e:
            raise HTTPException(status_code=e.status_code, detail=e.detail)
        if not _within("transcriptions", cfg.max_transcriptions):
            return limit_response("transcription")

    mime_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if mime_type not in AUDIO_TYPES:
        raise HTTPException(status_code=415, detail="This recording format is not supported. "
                                                    "Try a current version of Chrome, Edge, Firefox or Safari.")
    if language not in LANGUAGES:
        raise HTTPException(status_code=400, detail="Unknown dictation language.")

    audio = await read_bounded(request, MAX_AUDIO_BYTES)
    if not audio:
        raise HTTPException(status_code=400, detail="The recording is empty. Record again and speak after the "
                                                    "timer starts.")
    filename, container = AUDIO_TYPES[mime_type]
    if sniff_container(audio) != container:
        raise HTTPException(status_code=415, detail="The recording does not look like valid audio. Record again.")
    # Transcription is billed by the minute. The length is counted from the audio itself (audio_validation.py), on
    # every server and in every mode: a recording that cannot be counted completely is not sent anywhere.
    try:
        counted = audio_validation.measured_seconds(audio, container)
    except audio_validation.Unmeasurable as problem:
        logger.warning("Recording refused, not measurable: container=%s bytes=%d reason=%s", container, len(audio), problem.reason)
        raise HTTPException(status_code=415, detail=RECORDING_NOT_MEASURABLE)
    declared = audio_validation.duration_seconds(audio, container)
    seconds = max(counted, declared or 0.0)     # neither the packets nor the timestamps may say more than the limit
    logger.info("Recording received: container=%s bytes=%d seconds=%.1f counted=%.1f declared=%s", container, len(audio), seconds,
                counted, "none" if declared is None else f"{declared:.1f}")
    if seconds > MAX_RECORDING_SECONDS + RECORDING_GRACE_SECONDS:
        raise HTTPException(status_code=413, detail=RECORDING_TOO_LONG)

    try:
        if cfg.mock:
            text, detected = mock_transcript(language), []
        else:
            # Counted before sending, so a failed or timed-out request (which may still be billed) counts too.
            _reserve("transcriptions", cfg.max_transcriptions, "transcription")
            text, detected = await transcription_provider.transcribe(
                audio, filename=filename, mime_type=mime_type, languages=LANGUAGES[language],
            )
    except LimitReached as e:
        return limit_response(e.what)
    except TranscriptionError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    except HTTPException:
        raise
    except Exception:
        # Logged without the audio or any transcript text.
        logger.error("Transcription failed unexpectedly: audio_bytes=%d", len(audio), exc_info=True)
        raise HTTPException(status_code=500, detail="Something went wrong while transcribing. Please try again.")
    finally:
        del audio

    transcript = transcript_cleanup.normalize_whitespace(text)
    if not transcript:
        raise HTTPException(status_code=422, detail="No speech was recognised in the recording. Check your "
                                                    "microphone and try again.")
    if len(transcript) > MAX_TRANSCRIPT_CHARS:
        # Never cut: a shortened transcript could lose its last sentence, a deadline or a correction.
        # 90 seconds of speech is far below this, so an answer this long is rejected as a whole.
        logger.warning("Transcript over the limit, rejected whole: chars=%d", len(transcript))
        raise HTTPException(status_code=422, detail=TRANSCRIPT_TOO_LONG)
    return TranscriptionResponse(transcript=transcript, language=language, detected_languages=detected,
                                 mock=cfg.mock)


MOCK_TRANSCRIPTS = {
    "hi": "हमने आज सत्तर इंटरव्यू पूरे किए, actually पचहत्तर, और हम Friday का वादा नहीं कर सकते।",
    "hi-en": "Humne aaj seventy interviews complete kiye, actually seventy-five, aur hum Friday promise nahi kar sakte.",
}


def mock_transcript(language: str) -> str:
    """Synthetic, labelled text for DICTATION_MOCK. Never presented as a recognition result."""
    return "[Demo transcript] " + MOCK_TRANSCRIPTS.get(
        language, "Um we completed seventy interviews actually seventy-five today and we can't promise Friday.")


# ---------- Cleanup ----------

class Anchor(BaseModel):
    """Position in a version of the transcript, as JavaScript string indices (UTF-16)."""
    start: int
    end: int


class Anchors(BaseModel):
    cleaned: Anchor
    # None when secrets were replaced before cleanup: the positions would not fit the user's own text.
    original: Optional[Anchor] = None


class Correction(BaseModel):
    """A change that could alter the meaning. Only the user applies it, in the browser."""
    id: str
    original: str
    proposed: str
    reason: str
    category: str
    also_removes: List[str] = []
    # Stage 2, optional: present only on the speaker's own correction that also changes a "not", a condition, a doubt,
    # a promise, a figure or a date. It names those kinds; the review then asks for a second confirmation. A client
    # that does not know the field can ignore it.
    high_impact: List[str] = []
    anchors: Anchors


class RiskFlag(BaseModel):
    kind: str
    message: str


class CleanupResponse(BaseModel):
    cleaned_transcript: str
    review_notes: List[str] = []
    possible_corrections: List[Correction] = []
    risk_flags: List[RiskFlag] = []
    secrets_redacted: Optional[int] = None
    mock: bool = False


# exclude_unset: every field the application returns is set explicitly, so this only keeps `high_impact` out of the
# suggestions it does not apply to, and the answer for every other suggestion is byte for byte what it was.
@router.post("/dictation/cleanup", response_model=CleanupResponse, response_model_exclude_unset=True)
@usage_guard.spends("cleanup")
async def dictation_cleanup(req: transcript_cleanup.CleanupRequest, request: Request):
    cfg = _require(request, cleanup=True)
    try:
        if not cfg.mock:
            transcript_cleanup.configured_model()
            if not usage_guard.dictation_key():
                raise ProviderError(503, "Transcript cleanup is not configured yet: the API key is missing on the server.")
            # Counted before sending, so a failed or timed-out request (which may still be billed) counts too.
            _reserve("cleanups", cfg.max_cleanups, "cleanup")
        return await transcript_cleanup.cleanup(req, mock=cfg.mock)
    except LimitReached as e:
        return limit_response(e.what)
    except HTTPException:
        raise
    except ProviderError as e:
        raise HTTPException(status_code=e.status_code, detail=f"{e.detail} {transcript_cleanup.UNCHANGED}")
    except Exception:
        logger.error("Transcript cleanup failed unexpectedly: chars=%d", len(req.transcript), exc_info=True)
        raise HTTPException(status_code=500, detail=f"Transcript cleanup failed. {transcript_cleanup.UNCHANGED}")
