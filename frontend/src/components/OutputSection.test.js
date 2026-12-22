// Writing Studio result: integrity findings, the "unchanged" note and the optional suggestion (reliability stages 4 and 5).
// axios is mocked, so nothing leaves the test.
import { fireEvent, render, screen, within } from "@testing-library/react";
import axios from "axios";
import App from "@/App";
import OutputSection from "@/components/OutputSection";

jest.mock("axios");

const RESULT = {
  output: "The total is 1,204.",
  variations: null, mode: "grammar", detected_mode: null, why_good_fit: null,
  evaluation: { clarity: 9, professionalism: 8, personalization: null, suggestion: "Name the table." },
  secrets_redacted: null, integrity_findings: [], unchanged: null,
};
const FIGURE = {
  kind: "figure", severity: "high", certainty: "confirmed_difference",
  message: "The result has 1,204, which your text does not have, and your text has 1,240, which the result does not. A figure may have been changed.",
  output_quote: "The total is 1,204.", source_quote: "The total are 1,240.", variation: null,
};
const show = (result) => render(<OutputSection result={result} onRegenerate={() => {}} loading={false} />);

test("a finding is shown with what it is, what it says and both quotations, and the text stays as generated", () => {
  show({ ...RESULT, integrity_findings: [FIGURE] });
  const region = screen.getByRole("region", { name: "Check before you use this" });
  const items = within(region).getAllByRole("listitem");
  expect(items).toHaveLength(1);
  expect(items[0]).toHaveTextContent("Differs from your text");
  expect(items[0]).toHaveTextContent(FIGURE.message);
  expect(items[0]).toHaveTextContent("In the result: “The total is 1,204.”");
  expect(items[0]).toHaveTextContent("In your text: “The total are 1,240.”");
  expect(screen.getByTestId("output-card")).toHaveTextContent("The total is 1,204.");
  expect(screen.getByTestId("copy-btn")).toBeEnabled(); // a finding never blocks the user
});

test("the three kinds of statement have their own words, and a version is named", () => {
  show({
    ...RESULT,
    integrity_findings: [
      FIGURE,
      { ...FIGURE, kind: "profile_claim", certainty: "unsupported_addition", message: "The result says \"fluent\" about you.", source_quote: null, variation: "Confident" },
      { ...FIGURE, kind: "negation", severity: "medium", certainty: "possible_change", message: "Nothing in the result says \"not\" any more.", output_quote: null },
    ],
  });
  const items = screen.getAllByTestId("integrity-finding");
  expect(items.map((li) => li.querySelector(".integrity-tag").textContent)).toEqual(["Differs from your text", "Not in your text", "May have changed"]);
  expect(items[1]).toHaveTextContent("Confident version");
  expect(items[1]).not.toHaveTextContent("In your text:");
  expect(items[2]).not.toHaveTextContent("In the result:");
  expect(items[0]).toHaveClass("integrity-high");
  expect(items[2]).toHaveClass("integrity-medium");
});

test("the findings say what they are and never that the text was checked", () => {
  show({ ...RESULT, integrity_findings: [FIGURE] });
  const note = screen.getByTestId("integrity-footnote");
  expect(note).toHaveTextContent("They can be wrong and they can miss changes, so please read the result yourself.");
  expect(note).toHaveTextContent("The result was not altered.");
  expect(screen.getByTestId("output-section").textContent).not.toMatch(/verified|no issues|looks good|safe to send/i);
});

test.each([
  ["an empty list", []],
  ["no list, as from an older server", undefined],
  ["null, when the rules did not run", null],
  ["something that is not a list", "oops"],
])("without findings (%s) nothing is shown, and nothing claims the text was checked", (_, value) => {
  show({ ...RESULT, integrity_findings: value });
  expect(screen.queryByTestId("integrity-findings")).toBeNull();
  expect(screen.getByTestId("output-section").textContent).not.toMatch(/verified|checked|no issues|nothing found/i);
  expect(screen.getByTestId("output-card")).toHaveTextContent("The total is 1,204.");
});

test("a text that came back as written says so, once, and only for a single result", () => {
  const { unmount } = show({ ...RESULT, unchanged: true });
  expect(screen.getByRole("status")).toHaveTextContent("Nothing was changed: this is your text as you wrote it.");
  unmount();
  show({ ...RESULT, unchanged: null });
  expect(screen.queryByTestId("unchanged-note")).toBeNull();
});

test("no suggestion is shown when the server sends none (P5-17)", () => {
  show({ ...RESULT, evaluation: { ...RESULT.evaluation, suggestion: null } });
  expect(screen.getByTestId("evaluation-section")).toBeVisible();
  expect(screen.queryByTestId("eval-suggestion")).toBeNull();
});

describe("in the application", () => {
  beforeEach(() => {
    axios.post.mockReset();
  });

  test("findings appear under the result, and the user's own text stays in the editor", async () => {
    axios.post.mockResolvedValueOnce({ data: { ...RESULT, integrity_findings: [FIGURE] } });
    render(<App />);
    fireEvent.change(screen.getByTestId("main-input"), { target: { value: "The total are 1,240." } });
    fireEvent.click(screen.getByTestId("generate-btn"));
    expect(await screen.findByTestId("integrity-findings")).toBeVisible();
    expect(screen.getByTestId("main-input")).toHaveValue("The total are 1,240.");
    expect(axios.post).toHaveBeenCalledTimes(1);
  });

  test.each([
    [422, "The AI service declined to process this text. Its automatic filter does this for some texts, sometimes by mistake, and it does not say which part it objected to. Your text has not been changed: you can try again, or reword it slightly."],
    [429, "WriteWise is busy right now. Please try again in a moment."],
    [504, "The AI service took too long to respond. Your text has not been changed. Please try again."],
    [502, "The AI service had a temporary problem. Your text has not been changed. Please try again."],
  ])("after a provider failure (%s) the text is kept, no result is shown and nothing is sent again (P5-14)", async (status, detail) => {
    axios.post.mockRejectedValueOnce({ response: { status, data: { detail } } });
    render(<App />);
    fireEvent.change(screen.getByTestId("main-input"), { target: { value: "The reports was sent to the client." } });
    fireEvent.click(screen.getByTestId("generate-btn"));
    await screen.findByText(detail);
    expect(screen.getByTestId("main-input")).toHaveValue("The reports was sent to the client.");
    expect(screen.queryByTestId("output-section")).toBeNull();
    expect(screen.getByTestId("generate-btn")).toBeEnabled();
    expect(axios.post).toHaveBeenCalledTimes(1);
  });
});
