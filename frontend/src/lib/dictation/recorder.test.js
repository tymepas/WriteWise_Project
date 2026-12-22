import {
  AUDIO_CONSTRAINTS, CancelledError, RecordingSession, UPLOAD_TYPES, baseType, checkSupport, microphoneErrorMessage, pickMimeType,
} from "@/lib/dictation/recorder";
import { installFakeMedia, uninstallFakeMedia } from "@/testing/fakeMedia";

afterEach(() => {
  uninstallFakeMedia();
  jest.useRealTimers();
});

function session(overrides = {}) {
  const stopped = [];
  const errors = [];
  const instance = new RecordingSession({
    maxMs: 90_000, maxBytes: 3_000_000, onStop: (r) => stopped.push(r), onError: (e) => errors.push(e), ...overrides,
  });
  return { instance, stopped, errors };
}

test("only audio is requested, with best-effort speech constraints", async () => {
  const media = installFakeMedia();
  const { instance } = session();
  await instance.start();
  expect(media.calls).toEqual([AUDIO_CONSTRAINTS]);
  expect(media.calls[0].video).toBe(false);
  expect(media.calls[0].audio).toMatchObject({ echoCancellation: true, noiseSuppression: true, autoGainControl: true });
  instance.cancel();
});

test("the format is chosen with isTypeSupported and is one the server accepts", () => {
  installFakeMedia({ types: ["audio/mp4"] });
  expect(pickMimeType(window.MediaRecorder)).toBe("audio/mp4");
  installFakeMedia({ types: ["audio/ogg;codecs=opus"] });
  expect(pickMimeType(window.MediaRecorder)).toBe("audio/ogg;codecs=opus");
  for (const type of ["audio/webm;codecs=opus", "audio/mp4;codecs=mp4a.40.2", "audio/ogg"]) {
    expect(UPLOAD_TYPES).toContain(baseType(type));
  }
});

test("stopping keeps the recording with its real MIME type and releases the microphone", async () => {
  const media = installFakeMedia();
  const { instance, stopped } = session();
  await instance.start();
  media.recorder().push(1000);
  instance.stop();
  expect(stopped).toHaveLength(1);
  expect(stopped[0]).toMatchObject({ mimeType: "audio/webm;codecs=opus", bytes: 5000, reason: "user" });
  expect(stopped[0].blob.type).toBe("audio/webm;codecs=opus");
  expect(media.liveTracks()).toEqual([]);
});

test("cancelling discards the audio and releases the microphone", async () => {
  const media = installFakeMedia();
  const { instance, stopped } = session();
  await instance.start();
  instance.cancel();
  expect(stopped).toEqual([]);
  expect(media.liveTracks()).toEqual([]);
  expect(media.recorder().state).toBe("inactive");
});

test("a permission granted after cancelling is released immediately", async () => {
  const media = installFakeMedia({ permission: "deferred" });
  const { instance } = session();
  const starting = instance.start();
  instance.cancel();
  media.grant();
  await expect(starting).rejects.toBeInstanceOf(CancelledError);
  expect(media.streams).toHaveLength(1);
  expect(media.liveTracks()).toEqual([]);
  expect(media.recorders).toHaveLength(0);
});

test("a denied permission is reported with a clear message", async () => {
  installFakeMedia({ permission: "deny" });
  const { instance } = session();
  const error = await instance.start().catch((e) => e);
  expect(error.name).toBe("NotAllowedError");
  expect(microphoneErrorMessage(error)).toMatch(/blocked or dismissed/);
  expect(microphoneErrorMessage({ name: "NotFoundError" })).toMatch(/No microphone/);
  expect(microphoneErrorMessage({ name: "NotReadableError" })).toMatch(/in use/);
});

test("the time limit stops the recording and keeps it", async () => {
  jest.useFakeTimers();
  const media = installFakeMedia();
  const { instance, stopped } = session({ maxMs: 90_000 });
  await instance.start();
  jest.advanceTimersByTime(90_000);
  expect(stopped).toHaveLength(1);
  expect(stopped[0].reason).toBe("time-limit");
  expect(stopped[0].durationMs).toBeLessThanOrEqual(90_000);
  expect(media.liveTracks()).toEqual([]);
});

test("the size limit stops the recording before the upload limit is passed", async () => {
  const media = installFakeMedia({ finalChunk: 1000 });
  const { instance, stopped } = session({ maxBytes: 100_000 });
  await instance.start();
  media.recorder().push(50_000);
  expect(stopped).toEqual([]);
  media.recorder().push(41_000);
  expect(stopped).toHaveLength(1);
  expect(stopped[0].reason).toBe("size-limit");
  expect(stopped[0].bytes).toBe(92_000);
});

test("an ended microphone track stops the recording and keeps it", async () => {
  const media = installFakeMedia();
  const { instance, stopped } = session();
  await instance.start();
  media.streams[0].tracks[0].end();
  expect(stopped[0].reason).toBe("interrupted");
});

test("a session cannot be started twice", async () => {
  installFakeMedia();
  const { instance } = session();
  await instance.start();
  await expect(instance.start()).rejects.toThrow(/only be started once/);
  instance.cancel();
});

test("support detection explains what is missing", () => {
  expect(checkSupport({ isSecureContext: false, navigator: {} })).toEqual({ supported: false, reason: "insecure" });
  expect(checkSupport({ isSecureContext: true, navigator: {} }).reason).toBe("no-microphone-api");
  const navigatorWithMic = { mediaDevices: { getUserMedia: () => {} } };
  expect(checkSupport({ isSecureContext: true, navigator: navigatorWithMic }).reason).toBe("no-recorder");
  const NoFormats = function NoFormats() {};
  NoFormats.isTypeSupported = () => false;
  expect(checkSupport({ isSecureContext: true, navigator: navigatorWithMic, MediaRecorder: NoFormats }).reason).toBe("no-format");
});
