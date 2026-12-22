// Loaded by CRA's Jest before every unit and component test.
import "@testing-library/jest-dom";

// jsdom has no matchMedia. Tests can switch the emulated colour scheme with setSystemDark().
let systemDark = false;
const listeners = new Set();

window.matchMedia = (query) => ({
  get matches() {
    return query.includes("prefers-color-scheme: dark") ? systemDark : false;
  },
  media: query,
  onchange: null,
  addEventListener: (_type, listener) => listeners.add(listener),
  removeEventListener: (_type, listener) => listeners.delete(listener),
  addListener: (listener) => listeners.add(listener),
  removeListener: (listener) => listeners.delete(listener),
  dispatchEvent: () => false,
});

global.setSystemDark = (value) => {
  systemDark = value;
  listeners.forEach((listener) => listener({ matches: value }));
};

// Radix primitives measure elements with ResizeObserver, which jsdom lacks.
global.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// jsdom does not implement scrolling.
window.HTMLElement.prototype.scrollIntoView = function scrollIntoView() {};
window.HTMLElement.prototype.scrollTo = function scrollTo() {};

// The application asks the server whether Conversation Studio is available. In tests that mock axios without
// answering that question, the answer is "available", as on a configured server. A test file's own
// axios.get mock (set in its own beforeEach) replaces this.
const conversationStatus = (url) =>
  (typeof url === "string" && url.endsWith("/api/conversation/status")
    ? Promise.resolve({ data: { available: true, mock: false } })
    : undefined);

beforeEach(() => {
  const axios = require("axios");
  if (jest.isMockFunction(axios.get)) axios.get.mockImplementation(conversationStatus);
  systemDark = false;
  listeners.clear();
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  document.documentElement.className = "";
});
