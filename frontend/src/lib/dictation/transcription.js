// Requests to the Smart Dictation API. Audio goes up as the raw request body with its real MIME
// type (no base64, no multipart), so the upload stays as small as the recording itself.
import axios from "axios";

// Empty in production so requests go to the same origin (/api on Vercel).
const BACKEND_URL = process.env.REACT_APP_BACKEND_URL || "";
const API = `${BACKEND_URL}/api/dictation`;

const TRANSCRIBE_TIMEOUT_MS = 75_000;
const CLEANUP_TIMEOUT_MS = 75_000;

export const UNAVAILABLE = { available: false, cleanupAvailable: false, mock: false };

/** What the server offers. Any failure means "not available", so the studios never depend on it. */
export async function fetchStatus() {
  try {
    const response = await axios.get(`${API}/status`, { timeout: 10_000 });
    const data = response?.data;
    if (!data || (data.available !== true && data.cleanup_available !== true)) return UNAVAILABLE;
    // Reported separately: cleanup can still be offered for a transcript under review after the
    // transcription allowance is spent (and microphone buttons stay hidden while it is).
    return {
      available: data.available === true,
      cleanupAvailable: data.cleanup_available === true,
      mock: data.mock === true,
      maxSeconds: Number.isFinite(data.max_seconds) ? data.max_seconds : undefined,
      maxAudioBytes: Number.isFinite(data.max_audio_bytes) ? data.max_audio_bytes : undefined,
    };
  } catch {
    return UNAVAILABLE;
  }
}

export async function transcribe({ blob, mimeType, language, signal }) {
  const { data } = await axios.post(`${API}/transcribe`, blob, {
    headers: { "Content-Type": mimeType },
    params: { language },
    signal,
    timeout: TRANSCRIBE_TIMEOUT_MS,
  });
  if (typeof data?.transcript !== "string") throw Object.assign(new Error("Invalid response"), { invalidResponse: true });
  return { transcript: data.transcript, mock: data.mock === true };
}

export async function requestCleanup({ transcript, signal }) {
  const { data } = await axios.post(`${API}/cleanup`, { transcript }, { signal, timeout: CLEANUP_TIMEOUT_MS });
  if (typeof data?.cleaned_transcript !== "string" || !data.cleaned_transcript.trim()) {
    throw Object.assign(new Error("Invalid response"), { invalidResponse: true });
  }
  const strings = (list) => (Array.isArray(list) ? list.filter((item) => typeof item === "string" && item.trim()) : []);
  const objects = (list) => (Array.isArray(list) ? list.filter((item) => item && typeof item === "object") : []);
  const corrections = objects(data.possible_corrections).filter((c) => typeof c.original === "string");
  const placed = (c) => c.id && c.anchors && typeof c.proposed === "string";
  return {
    cleaned: data.cleaned_transcript,
    notes: strings(data.review_notes),
    // With a position: the user can accept or reject them. Without one (recorded results from before
    // Phase 4C): for information only.
    suggestions: corrections.filter(placed),
    corrections: corrections.filter((c) => !placed(c)),
    flags: objects(data.risk_flags).filter((f) => typeof f.message === "string"),
    mock: data.mock === true,
    secretsRedacted: Number.isInteger(data.secrets_redacted) ? data.secrets_redacted : 0,
  };
}

/**
 * "transcription" or "cleanup" when the server says that operation's request cap for this server
 * session is spent (429 with a "limit_reached" field). A provider rate limit is a plain 429 and
 * returns null here: it is temporary and may be retried.
 */
export function limitReached(error) {
  const value = error?.response?.status === 429 ? error.response.data?.limit_reached : null;
  return value === "transcription" || value === "cleanup" ? value : null;
}

export const isCancelled = (error) =>
  error?.name === "CanceledError" || error?.name === "AbortError" || error?.code === "ERR_CANCELED";

/** A message that is safe to show. Server messages are used only when they are plain text. */
export function requestErrorMessage(error, fallback) {
  if (error?.invalidResponse) return "The service returned an unexpected response. Please try again.";
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string" && detail && detail.length < 400) return detail;
  const status = error?.response?.status;
  if (status === 413) return "The recording is too large to transcribe. Record a shorter clip.";
  if (status === 415) return "This recording format is not supported. Try a current version of Chrome, Edge, Firefox or Safari.";
  if (status === 429) return "Too many requests. Please wait a minute and try again.";
  if (error?.code === "ECONNABORTED") return "The request took too long. Please try again.";
  if (!error?.response) return "Could not reach WriteWise. Check your connection and try again.";
  return fallback;
}
