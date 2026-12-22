// Component tests for the application shell. axios is mocked, so nothing leaves the test.
import { fireEvent, render, screen, within } from "@testing-library/react";
import axios from "axios";
import App from "@/App";

jest.mock("axios");

beforeEach(() => {
  axios.post.mockReset();
  axios.post.mockRejectedValue(new Error("Unexpected API call in a component test"));
});

const workspace = () => screen.getByRole("group", { name: "Workspace" });
const studioButton = (name) => within(workspace()).getByRole("button", { name });

test("Writing Studio is the default workspace", () => {
  render(<App />);
  expect(studioButton("Writing Studio")).toHaveAttribute("aria-pressed", "true");
  expect(studioButton("Conversation Studio")).toHaveAttribute("aria-pressed", "false");
  expect(screen.getByTestId("studio-panel-writing")).toBeVisible();
  expect(screen.getByTestId("studio-panel-conversation")).not.toBeVisible();
  expect(screen.getByTestId("ai-status")).toHaveTextContent("Ready to write");
});

test("Writing Studio is the first navigation option and Conversation Studio the second", () => {
  render(<App />);
  const names = within(workspace()).getAllByRole("button").map((button) => button.textContent);
  expect(names).toEqual(["Writing Studio", "Conversation Studio"]);
});

test("Conversation Studio can be selected, and each switch button controls its panel", () => {
  render(<App />);
  fireEvent.click(studioButton("Conversation Studio"));
  expect(studioButton("Conversation Studio")).toHaveAttribute("aria-pressed", "true");
  expect(studioButton("Conversation Studio")).toHaveAttribute("aria-controls", "studio-panel-conversation");
  expect(studioButton("Writing Studio")).toHaveAttribute("aria-controls", "studio-panel-writing");
  expect(document.getElementById("studio-panel-conversation")).toBeVisible();
  expect(screen.getByTestId("studio-panel-writing")).not.toBeVisible();
  expect(screen.getByTestId("ai-status")).toHaveTextContent("Ready to reply");
});

test("both studios keep their text when switching back and forth", () => {
  render(<App />);
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "Draft text" } });
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.change(screen.getByTestId("cs-intent-input"), { target: { value: "Ask for Monday" } });
  fireEvent.click(studioButton("Writing Studio"));
  expect(screen.getByTestId("main-input")).toHaveValue("Draft text");
  fireEvent.click(studioButton("Conversation Studio"));
  expect(screen.getByTestId("cs-intent-input")).toHaveValue("Ask for Monday");
  expect(axios.post).not.toHaveBeenCalled();
});

test("both studios say their text goes to OpenAI, without absolute storage claims (Phase 3)", () => {
  render(<App />);
  const writingGuide = screen.getByRole("region", { name: "How Writing Studio works" });
  expect(writingGuide).toHaveTextContent("Processed by OpenAI. Avoid confidential text.");
  const privacy = screen.getByTestId("cs-privacy");
  expect(privacy).toHaveTextContent("sent to OpenAI, an external AI service");
  expect(privacy).toHaveTextContent("leave out passwords and anything confidential");
  expect(privacy).toHaveTextContent("Always read the reply before you send it");
  for (const text of [writingGuide.textContent, privacy.textContent]) {
    expect(text).not.toMatch(/nothing is (saved|stored)|not saved anywhere|anthropic|claude|zero retention/i);
  }
});

test("Writing Studio's OpenAI notice stays visible after a result is generated (Phase 3.6)", async () => {
  axios.post.mockResolvedValueOnce({
    data: {
      output: "Thank you for the update. I have corrected the grammar in your draft.",
      variations: null, detected_mode: null, why_good_fit: null,
      evaluation: { clarity: 9, professionalism: 8, personalization: null, suggestion: "Add a clear next step." },
      secrets_redacted: null,
    },
  });
  render(<App />);
  const notice = () => screen.getByTestId("ws-privacy");
  expect(notice()).toBeVisible();
  expect(notice()).toHaveTextContent(
    "Your text is processed by OpenAI to generate results. Avoid sharing confidential or sensitive information.");
  fireEvent.change(screen.getByTestId("main-input"), { target: { value: "their going to the meeting" } });
  fireEvent.click(screen.getByTestId("generate-btn"));
  expect(await screen.findByTestId("output-section")).toBeVisible();
  // The workflow guide (which also mentions OpenAI) is gone once a result exists; this notice is not.
  expect(screen.queryByRole("region", { name: "How Writing Studio works" })).toBeNull();
  expect(notice()).toBeVisible();
  expect(axios.post).toHaveBeenCalledTimes(1);
});

test("each studio has its own workflow guide, and neither is in the shared header", () => {
  const { container } = render(<App />);
  const header = container.querySelector(".site-header");
  const writingGuide = screen.getByRole("region", { name: "How Writing Studio works" });
  const conversationGuide = screen.getByTestId("conversation-guide");
  expect(header).not.toContainElement(writingGuide);
  expect(header).not.toContainElement(conversationGuide);
  expect(screen.getByTestId("context-panel")).toContainElement(writingGuide);
  expect(screen.getByTestId("cs-compose")).toContainElement(conversationGuide);
  expect(within(writingGuide).getAllByRole("listitem").map((li) => li.querySelector(".workflow-step-title").textContent))
    .toEqual(["Add your text", "Choose a writing mode", "Improve your writing", "Review and copy"]);
  // The Conversation Studio panel is hidden while Writing Studio is active.
  expect(within(conversationGuide).getAllByRole("listitem", { hidden: true })).toHaveLength(4);
  // Icons and step numbers are decorative.
  writingGuide.querySelectorAll("svg, .workflow-step-number").forEach((el) => {
    expect(el.closest("[aria-hidden='true']")).not.toBeNull();
  });
});

test("changing the theme keeps the active studio", () => {
  render(<App />);
  fireEvent.click(studioButton("Conversation Studio"));
  fireEvent.click(screen.getByRole("radio", { name: "Dark theme" }));
  expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  expect(studioButton("Conversation Studio")).toHaveAttribute("aria-pressed", "true");
});

test("the theme selector is a labelled radio group that changes the theme", () => {
  render(<App />);
  const group = screen.getByRole("radiogroup", { name: "Theme" });
  const radios = within(group).getAllByRole("radio");
  expect(radios.map((r) => r.getAttribute("aria-label"))).toEqual(["Light theme", "Dark theme", "Match system theme"]);
  fireEvent.click(within(group).getByRole("radio", { name: "Dark theme" }));
  expect(document.documentElement).toHaveAttribute("data-theme", "dark");
  expect(within(group).getByRole("radio", { name: "Dark theme" })).toHaveAttribute("aria-checked", "true");
});
