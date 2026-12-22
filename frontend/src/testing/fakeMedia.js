// Test-only stand-ins for getUserMedia and MediaRecorder. No real microphone is used by any test.
// Imported only by *.test.js files, so it is never part of the production bundle.

export class FakeTrack {
  constructor() {
    this.kind = "audio";
    this.readyState = "live";
    this.listeners = {};
  }

  stop() {
    this.readyState = "ended";
  }

  addEventListener(type, listener) {
    (this.listeners[type] ||= []).push(listener);
  }

  /** The browser ending the track (for example, a microphone unplugged). */
  end() {
    this.readyState = "ended";
    (this.listeners.ended || []).forEach((listener) => listener());
  }
}

export class FakeStream {
  constructor() {
    this.tracks = [new FakeTrack()];
  }

  getTracks() {
    return this.tracks;
  }

  getAudioTracks() {
    return this.tracks;
  }
}

/**
 * Installs the fakes on window/navigator. `permission` is "grant", "deny", "deferred" or a DOMException name.
 * With "deferred", call media.grant() or media.deny() later to answer the pending prompt.
 */
export function installFakeMedia({ permission = "grant", types = ["audio/webm;codecs=opus", "audio/webm"], finalChunk = 4000 } = {}) {
  const media = { streams: [], recorders: [], calls: [], grant: null, deny: null };

  class FakeMediaRecorder {
    static isTypeSupported(type) {
      return types.includes(type);
    }

    constructor(stream, options = {}) {
      this.stream = stream;
      this.options = options;
      this.mimeType = options.mimeType || "";
      this.state = "inactive";
      this.listeners = {};
      media.recorders.push(this);
    }

    addEventListener(type, listener) {
      (this.listeners[type] ||= []).push(listener);
    }

    emit(type, event = {}) {
      (this.listeners[type] || []).forEach((listener) => listener(event));
    }

    start(timeslice) {
      this.timeslice = timeslice;
      this.state = "recording";
    }

    /** Simulates a periodic dataavailable event of `size` bytes. */
    push(size) {
      this.emit("dataavailable", { data: new Blob([new Uint8Array(size)], { type: this.mimeType }) });
    }

    stop() {
      if (this.state === "inactive") return;
      this.state = "inactive";
      this.push(finalChunk);
      this.emit("stop");
    }
  }

  const getUserMedia = jest.fn((constraints) => {
    media.calls.push(constraints);
    const make = () => {
      const stream = new FakeStream();
      media.streams.push(stream);
      return stream;
    };
    if (permission === "grant") return Promise.resolve(make());
    if (permission === "deferred") {
      return new Promise((resolve, reject) => {
        media.grant = () => resolve(make());
        media.deny = () => reject(new DOMException("Permission denied", "NotAllowedError"));
      });
    }
    const name = permission === "deny" ? "NotAllowedError" : permission;
    return Promise.reject(new DOMException("Microphone unavailable", name));
  });

  window.MediaRecorder = FakeMediaRecorder;
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });
  Object.defineProperty(window, "isSecureContext", { configurable: true, value: true });
  media.getUserMedia = getUserMedia;
  media.liveTracks = () => media.streams.flatMap((s) => s.tracks).filter((t) => t.readyState === "live");
  media.recorder = () => media.recorders[media.recorders.length - 1];
  return media;
}

export function uninstallFakeMedia() {
  delete window.MediaRecorder;
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: undefined });
}
