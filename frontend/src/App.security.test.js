// Phase 7: Conversation Studio is offered only when the server says it is available. axios is mocked.
import { render, screen, waitFor, within } from "@testing-library/react";
import axios from "axios";
import App from "@/App";

jest.mock("axios");

const answer = (reply) => axios.get.mockImplementation((url) =>
  (url.endsWith("/api/conversation/status") ? reply() : undefined));
const workspace = () => screen.getByRole("group", { name: "Workspace" });
const names = () => within(workspace()).getAllByRole("button").map((button) => button.textContent);

beforeEach(() => {
  axios.post.mockReset();
  axios.post.mockRejectedValue(new Error("Unexpected API call in a component test"));
});

test("until the server has answered, the button keeps its place but is marked as not shown", async () => {
  let resolve;
  answer(() => new Promise((res) => { resolve = res; }));
  render(<App />);
  expect(workspace()).toHaveClass("is-pending");
  expect(screen.getByTestId("studio-conversation")).toHaveAttribute("data-studio", "conversation");
  resolve({ data: { available: true, mock: false } });
  await waitFor(() => expect(workspace()).not.toHaveClass("is-pending"));
  expect(names()).toEqual(["Writing Studio", "Conversation Studio"]);
});

test.each([
  ["the server says it is unavailable", () => Promise.resolve({ data: { available: false, mock: false } })],
  ["the question fails", () => Promise.reject(new Error("503"))],
  ["the answer is not an explicit yes", () => Promise.resolve({ data: { available: "yes" } })],
  ["the answer is empty", () => Promise.resolve({})],
])("Conversation Studio is not offered when %s, and Writing Studio is untouched", async (_name, reply) => {
  answer(reply);
  render(<App />);
  await waitFor(() => expect(names()).toEqual(["Writing Studio"]));
  expect(screen.queryByTestId("studio-panel-conversation")).toBeNull();
  expect(screen.queryByTestId("conversation-studio")).toBeNull();
  expect(screen.getByTestId("studio-panel-writing")).toBeVisible();
  expect(screen.getByTestId("ai-status")).toHaveTextContent("Ready to write");
  expect(workspace()).not.toHaveClass("is-pending");
});

test("the question goes to the status endpoint only, once, with a time limit", async () => {
  answer(() => Promise.resolve({ data: { available: true, mock: false } }));
  render(<App />);
  await waitFor(() => expect(workspace()).not.toHaveClass("is-pending"));
  const asked = axios.get.mock.calls.filter(([url]) => url.endsWith("/api/conversation/status"));
  expect(asked).toHaveLength(1);
  expect(asked[0][1]).toEqual({ timeout: 10000 });
});
