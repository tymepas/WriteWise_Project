// Microphone recording with the browser's own APIs (getUserMedia + MediaRecorder). No libraries.
//
// One RecordingSession is one use of the microphone. It asks for audio only, records into memory,
// and releases every track as soon as recording stops or is cancelled, including the case where the
// user cancels while the browser's permission prompt is still open and permission arrives later.

export const DEFAULT_LIMITS = { maxMs: 90_000, maxBytes: 3_000_000 };

// Preferred first. Chrome, Edge and Firefox record WebM/Opus; Safari records MP4 (AAC). All of these
// are accepted by the transcription endpoint. The real type is read back from the recorder.
export const CANDIDATE_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/mp4;codecs=mp4a.40.2",
  "audio/mp4",
  "audio/ogg;codecs=opus",
  "audio/ogg",
];

// Must match AUDIO_TYPES in backend/dictation.py.
export const UPLOAD_TYPES = [
  "audio/webm", "audio/ogg", "audio/mp4", "audio/m4a", "audio/x-m4a", "audio/mpeg",
  "audio/wav", "audio/x-wav", "audio/wave", "audio/flac",
];

// Best effort: browsers may ignore any of these. They are not a promise of enhanced speech.
export const AUDIO_CONSTRAINTS = {
  audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
  video: false,
};

// Speech needs far less; this keeps 90 s of audio around 0.7 MB, well under the upload limit.
const AUDIO_BITS_PER_SECOND = 64_000;
const TIMESLICE_MS = 1_000;
// Stop early enough that the final chunk cannot push the recording past the upload limit.
const SIZE_STOP_RATIO = 0.9;

export const baseType = (mimeType) => String(mimeType || "").split(";")[0].trim().toLowerCase();

export function pickMimeType(Recorder) {
  if (typeof Recorder?.isTypeSupported !== "function") return "";
  return CANDIDATE_TYPES.find((type) => {
    try {
      return Recorder.isTypeSupported(type);
    } catch {
      return false;
    }
  }) || "";
}

/** Whether this browser and page can record. `reason` explains why not. */
export function checkSupport(env = window) {
  if (env.isSecureContext === false) return { supported: false, reason: "insecure" };
  if (typeof env.navigator?.mediaDevices?.getUserMedia !== "function") return { supported: false, reason: "no-microphone-api" };
  if (typeof env.MediaRecorder !== "function") return { supported: false, reason: "no-recorder" };
  if (typeof env.MediaRecorder.isTypeSupported === "function" && !pickMimeType(env.MediaRecorder)) {
    return { supported: false, reason: "no-format" };
  }
  return { supported: true, reason: null };
}

export class CancelledError extends Error {
  constructor() {
    super("Recording cancelled");
    this.name = "CancelledError";
  }
}

const stopTracks = (stream) => stream?.getTracks?.().forEach((track) => {
  try {
    track.stop();
  } catch {
    /* already stopped */
  }
});

/**
 * Lifecycle: start() -> recording -> stop(reason) -> onStop({ blob, mimeType, bytes, durationMs, reason }).
 * cancel() at any point releases the microphone and discards the audio; onStop is not called.
 * stop() is also called by the session itself for the time limit, the size limit and a track that ends.
 */
export class RecordingSession {
  constructor({ maxMs = DEFAULT_LIMITS.maxMs, maxBytes = DEFAULT_LIMITS.maxBytes, onStop, onError, env = window, now = () => Date.now() } = {}) {
    this.maxMs = maxMs;
    this.maxBytes = maxBytes;
    this.onStop = onStop;
    this.onError = onError;
    this.env = env;
    this.now = now;
    this.state = "idle";
    this.chunks = [];
    this.bytes = 0;
    this.stream = null;
    this.recorder = null;
    this.timer = null;
    this.startedAt = null;
    this.durationMs = 0;
    this.reason = null;
  }

  async start() {
    if (this.state !== "idle") throw new Error("A recording session can only be started once.");
    this.state = "requesting";
    let stream;
    try {
      stream = await this.env.navigator.mediaDevices.getUserMedia(AUDIO_CONSTRAINTS);
    } catch (error) {
      if (this.state === "cancelled") throw new CancelledError();
      this.state = "failed";
      throw error;
    }
    // Cancelled while the permission prompt was open: release the microphone at once.
    if (this.state === "cancelled") {
      stopTracks(stream);
      throw new CancelledError();
    }
    this.stream = stream;

    const mimeType = pickMimeType(this.env.MediaRecorder);
    let recorder;
    try {
      recorder = new this.env.MediaRecorder(stream, {
        ...(mimeType ? { mimeType } : {}),
        audioBitsPerSecond: AUDIO_BITS_PER_SECOND,
      });
    } catch (error) {
      this.release();
      this.state = "failed";
      throw error;
    }
    this.recorder = recorder;
    this.requestedType = mimeType;

    recorder.addEventListener("dataavailable", (event) => {
      if (this.state === "cancelled" || !event.data?.size) return;
      this.chunks.push(event.data);
      this.bytes += event.data.size;
      if (this.bytes >= this.maxBytes * SIZE_STOP_RATIO) this.stop("size-limit");
    });
    recorder.addEventListener("stop", () => this.finish());
    recorder.addEventListener("error", () => {
      if (this.state === "cancelled" || this.state === "stopped") return;
      this.cancel();
      this.onError?.(Object.assign(new Error("Recording failed"), { name: "RecordingError" }));
    });
    // A disconnected or revoked microphone ends its track. Keep what was recorded.
    stream.getAudioTracks?.().forEach((track) => track.addEventListener?.("ended", () => this.stop("interrupted")));

    recorder.start(TIMESLICE_MS);
    this.startedAt = this.now();
    this.state = "recording";
    this.timer = setTimeout(() => this.stop("time-limit"), this.maxMs);
  }

  elapsedMs() {
    if (this.state === "recording") return Math.min(this.maxMs, this.now() - this.startedAt);
    return this.durationMs;
  }

  /** Ends the recording and keeps it. The microphone is released immediately. */
  stop(reason = "user") {
    if (this.state !== "recording") return;
    this.state = "stopping";
    this.reason = reason;
    clearTimeout(this.timer);
    this.durationMs = Math.min(this.maxMs, this.now() - this.startedAt);
    try {
      if (this.recorder.state !== "inactive") this.recorder.stop();
      else this.finish();
    } catch {
      this.finish();
    }
    this.release();
  }

  finish() {
    if (this.state !== "stopping") return;
    this.state = "stopped";
    this.release();
    const mimeType = this.recorder?.mimeType || this.requestedType || this.chunks[0]?.type || "";
    const blob = new Blob(this.chunks, { type: mimeType });
    this.chunks = [];
    this.onStop?.({ blob, mimeType, bytes: blob.size, durationMs: this.durationMs, reason: this.reason });
  }

  /** Discards everything. Safe to call in any state, including while permission is pending. */
  cancel() {
    if (this.state === "stopped" || this.state === "cancelled") return;
    this.state = "cancelled";
    clearTimeout(this.timer);
    try {
      if (this.recorder && this.recorder.state !== "inactive") this.recorder.stop();
    } catch {
      /* already inactive */
    }
    this.release();
    this.chunks = [];
  }

  release() {
    stopTracks(this.stream);
    this.stream = null;
  }
}

/** A readable message for a getUserMedia or recorder failure. */
export function microphoneErrorMessage(error, support = { supported: true }) {
  if (!support.supported) return unsupportedMessage(support.reason);
  switch (error?.name) {
    case "NotAllowedError":
    case "SecurityError":
    case "PermissionDeniedError":
      return "Microphone access was blocked or dismissed. Allow the microphone for this site in your browser settings, then try again.";
    case "NotFoundError":
    case "OverconstrainedError":
    case "DevicesNotFoundError":
      return "No microphone was found. Connect a microphone and try again.";
    case "NotReadableError":
    case "AbortError":
    case "TrackStartError":
      return "The microphone could not be started. It may be in use by another application.";
    case "RecordingError":
      return "Recording failed. Nothing was sent. Please try again.";
    case "TypeError":
      return unsupportedMessage("no-microphone-api");
    default:
      return "The microphone could not be started. Please try again.";
  }
}

export function unsupportedMessage(reason) {
  if (reason === "insecure") return "Dictation needs a secure (HTTPS) connection. Open WriteWise over HTTPS to use the microphone.";
  if (reason === "no-format") return "This browser cannot record audio in a format WriteWise accepts. Try a current version of Chrome, Edge, Firefox or Safari.";
  return "This browser does not support audio recording. Try a current version of Chrome, Edge, Firefox or Safari.";
}
