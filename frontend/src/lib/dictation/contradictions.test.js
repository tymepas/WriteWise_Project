import { findCommitmentConflicts } from "@/lib/dictation/contradictions";
import { findSpokenCorrections } from "@/lib/dictation/cleanup";

// The exact transcript returned by gpt-transcribe in Stage A Test 2 (16 Dec 2026). The speaker said
// "No, wait"; the recogniser wrote "I know it", so no correction phrase was left to detect.
const STAGE_A_TEST_2 =
  "We will finish this by Friday. I know it. We cannot commit to the Friday. So because request an extension " +
  "until Monday, please do not guarantee completion by Monday, please keep the response professional and diplomatic.";

const subjects = (text) => findCommitmentConflicts(text).map((c) => c.subject);

test("the Stage A transcript: no correction phrase, but the Friday conflict is found", () => {
  expect(findSpokenCorrections(STAGE_A_TEST_2)).toEqual([]);
  expect(findCommitmentConflicts(STAGE_A_TEST_2)).toEqual([{
    subject: "Friday",
    commits: "We will finish this by Friday.",
    rulesOut: "We cannot commit to the Friday.",
    commitsClause: "We will finish this by Friday.",
    rulesOutClause: "We cannot commit to the Friday.",
  }]);
});

test.each([
  "The client expects us to finish by Friday, but we cannot commit to Friday.",
  "They said we will deliver on Monday. We cannot guarantee Monday.",
  "The sender wants delivery by Tuesday. Do not confirm Tuesday.",
])("reported speech is a clarification, not the user's commitment: %s", (text) => {
  expect(findCommitmentConflicts(text)).toEqual([]);
});

// Transcripts returned by gpt-transcribe in Stage B (16 Dec 2026), with the review warnings each
// produced live. Replayed here so the detectors keep behaving the same way on real output.
test.each([
  ["B1", "We will complete all the interviews by Thursday. No wait, we cannot commit to Thursday. Please request an extension until Monday, but do not guarantee completion by Monday. Keep the response professional and reassuring. Thanks.", ["Thursday"], 1],
  ["B2", "The incident rate is lower than expected, which is affecting fieldwork progress. We are reviewing the feasibility of the remaining quotas and coordinating with our recruitment partners to improve the completion rate.", [], 0],
  ["B3", "The estimated project budget is 1,50,000 rupees. Actually, sorry, the revised estimate is 1,75,000 rupees excluding GST. This is an estimate only and has not been approved by the client.", [], 1],
  ["B4", "Mention that the project started on the 15th of December 2026 and that the next progress update is scheduled for the 18th of December 2026. Keep the message concise.", [], 0],
  ["B5", "Make the response more diplomatic. Do not change the existing number or introduce any new deadline commitments.", [], 0],
  ["B6", "आज हमने पचहत्तर इंटरव्यू पूरे किए हैं। अभी हम शुक्रवार तक काम पूरा करने का वादा नहीं कर सकते। कृपया सोमवार तक का अतिरिक्त समय मांगें, लेकिन काम पूरा होने की कोई गारंटी न दें।", [], 0],
  ["Hinglish (auto)", "आज हमने 75 इंटरव्यूज़ कंप्लीट किए हैं, लेकिन इंसिडेंट रेट काफी लो है। फ्राइडे का कमिटमेंट मत देना, क्लाइंट से मंडे तक एक्सटेंशन रिक्वेस्ट करना, बट कंप्लीशन की गारंटी मत देना। रिस्पॉन्स को प्रोफेशनल और पॉलाइट होना चाहिए।", [], 0],
])("Stage B live transcript %s: conflicts and correction phrases as observed", (_id, text, conflicts, corrections) => {
  expect(findCommitmentConflicts(text).map((c) => c.subject)).toEqual(conflicts);
  expect(findSpokenCorrections(text)).toHaveLength(corrections);
});

test("requesting an extension and refusing to guarantee Monday is not a conflict", () => {
  expect(subjects(STAGE_A_TEST_2)).not.toContain("Monday");
  expect(subjects("Please request an extension until Monday. Do not guarantee completion by Monday.")).toEqual([]);
  expect(subjects("We will request an extension until Monday, but do not guarantee completion by Monday.")).toEqual([]);
});

test.each([
  ["We will finish by Friday. We cannot commit to Friday.", "Friday"],
  ["We guarantee delivery on Monday. Do not guarantee delivery on Monday.", "Monday"],
  ["Confirm completion by Tuesday. We cannot confirm Tuesday.", "Tuesday"],
  ["We can send it by 5 p.m. tomorrow. We won't be able to send it by 5 p.m.", "5 pm"],
  ["We will deliver on the 20th. We cannot promise the 20th.", "The 20"],
  ["Tell them we will finish by March 4. Actually we can't finish by 4 March.", "March 4"],
  ["We guarantee delivery. Please do not guarantee delivery.", "Guarantee delivery"],
  ["We will finish by Friday, no wait, we cannot commit to Friday.", "Friday"],
])("opposing commitments for the same deadline or action are found: %s", (text, subject) => {
  expect(subjects(text)).toContain(subject);
});

test.each([
  "We cannot deliver by Friday, but we can deliver by Monday.",
  "We cannot finish by Friday. We will finish by Monday.",
  "The client wants it by Friday. We cannot commit to Friday.",
  "They asked for Friday. Please ask for an extension until Monday.",
  "Maybe we can finish by Friday. We cannot promise Friday.",
  "We can finish by Friday if they send the files today. We cannot promise Friday otherwise.",
  "Can we finish by Friday? We cannot commit to Friday.",
  "We will not finish by Friday. Friday is not possible.",
  "We confirm receipt of the files. We cannot confirm the delivery date.",
  "We completed 75 interviews today. The incidence rate is quite low.",
  // Stage A Test 1, as recognised: a corrected number, no deadline.
  "Hello, we completed 70 interviews today. Actually, sorry, we completed 75 interviews. The incident rate is quite low, and our team is actively monitoring field progress.",
  "We will finish by Friday, sorry, by Friday morning.",
  "",
])("no conflict is reported for: %s", (text) => {
  expect(findCommitmentConflicts(text)).toEqual([]);
});

test("explicit negations in Hindi and Hinglish count as ruling out", () => {
  expect(subjects("Hum Friday tak finish kar denge, we will finish by Friday. Friday tak commit nahi kar sakte.")).toContain("Friday");
  expect(subjects("हम शुक्रवार तक deliver will करेंगे। हम शुक्रवार का वादा नहीं कर सकते, cannot commit.")).toContain("Friday");
});

test("editing one side away resolves the conflict", () => {
  expect(subjects(STAGE_A_TEST_2)).toEqual(["Friday"]);
  const edited = STAGE_A_TEST_2.replace("We will finish this by Friday. I know it. ", "");
  expect(findCommitmentConflicts(edited)).toEqual([]);
});

test("a deadline and an object found in the same two clauses are reported once", () => {
  expect(findCommitmentConflicts("We guarantee delivery on Tuesday. Do not guarantee delivery on Tuesday.")).toMatchObject([{
    subject: "Tuesday",
    commits: "We guarantee delivery on Tuesday.",
    rulesOut: "Do not guarantee delivery on Tuesday.",
  }]);
});

test("long clauses are shortened visibly in the excerpt", () => {
  const long = `We will finish the ${"very ".repeat(60)}large report by Friday. We cannot commit to Friday.`;
  const [conflict] = findCommitmentConflicts(long);
  expect(conflict.commits.endsWith("…")).toBe(true);
  expect(conflict.commits.length).toBeLessThanOrEqual(160);
  expect(conflict.commits.startsWith("We will finish the very")).toBe(true);
});
