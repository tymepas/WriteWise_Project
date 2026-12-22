// Synthetic API responses with the same shape as the backend's. No real conversation data.

const INITIAL_REPLY =
  "Thank you for checking in.\n\nWe completed 70 interviews today. I am not able to confirm the remaining " +
  "interviews by Friday.\n\nWould it be possible to extend the deadline to Monday?\n\nBest regards,";

const SHORT_REPLY =
  "Thanks for checking in. We completed 70 interviews today, so I cannot confirm Friday. " +
  "Could we extend to Monday?";

const conversationInitial = {
  turn_type: "initial",
  understanding: {
    summary: "The sender wants confirmation that the remaining interviews will be done by Friday.",
    sender_concerns: ["Fieldwork is slower than planned"],
    requested_actions: ["Confirm completion by Friday"],
    deadlines: ["Friday, set by the sender"],
    uncertainties: ["Whether Monday is acceptable"],
  },
  reply: INITIAL_REPLY,
  commentary: "Reports progress, declines Friday and asks for Monday.",
  clarifying_question: null,
  facts: [
    { text: "We completed 70 interviews today", source: "user" },
    { text: "The sender asked for completion by Friday", source: "sender" },
  ],
  constraints: ["Do not commit to Friday", "Request an extension until Monday"],
  constraint_kinds: ["content", "content"],
  ledger_changes: [],
  warnings: [{ message: "The sender may ask for a firm Monday commitment.", source: "model" }],
  suggestions: ["Make it shorter"],
  secrets_redacted: null,
  mock: false,
};

const conversationRefined = {
  ...conversationInitial,
  turn_type: "refinement",
  understanding: null,
  reply: SHORT_REPLY,
  commentary: "Shortened the reply.",
  constraints: [...conversationInitial.constraints, "Keep the reply short"],
  constraint_kinds: ["content", "content", "length"],
  ledger_changes: [{ action: "added", kind: "constraint", before: "", after: "Keep the reply short" }],
  warnings: [],
  suggestions: ["Make it more diplomatic"],
};

// "Actually, provide a detailed explanation" after "Make it shorter": the server replaced the preference.
const conversationOverridden = {
  ...conversationRefined,
  reply: INITIAL_REPLY,
  commentary: "Expanded the reply, as you asked.",
  constraints: [...conversationInitial.constraints, "Give a detailed reply"],
  ledger_changes: [{
    action: "updated", kind: "constraint", before: "Keep the reply short", after: "Give a detailed reply",
  }],
};

// A style change that made a short reply longer: the server adds a note and leaves the reply alone.
const conversationGrew = {
  ...conversationRefined,
  reply: `${SHORT_REPLY} We would be very grateful for your patience and understanding.`,
  constraints: [...conversationRefined.constraints, "Use a diplomatic tone"],
  constraint_kinds: [...conversationRefined.constraint_kinds, "tone"],
  ledger_changes: [{ action: "added", kind: "constraint", before: "", after: "Use a diplomatic tone" }],
  warnings: [{
    message: "You asked to keep the reply short, and it has grown from 20 to 30 words. Nothing was cut. " +
      "Ask for a shorter version if this is too long.",
    source: "check",
  }],
};

// A fact neither person stated, an indirect promise the user did not make, and the note of the first draft again.
const conversationUnconfirmed = {
  ...conversationRefined,
  reply: "Our team has deployed additional vendors, and everything will be with you by Monday.",
  facts: [...conversationInitial.facts, { text: "The team has deployed additional vendors in three cities to speed up the fieldwork", source: "assumed" }],
  warnings: [
    { message: "The reply states Monday as a firm commitment, but you asked to request it, not promise it. Check: " +
        "\"Our team has deployed additional vendors, and everything will be with you by Monday.\"", source: "check" },
    { message: "The sender may ask for a firm commitment to Monday.", source: "model" },
  ],
};

const generateResult = {
  output: "Thank you for the update. I have corrected the grammar in your draft.",
  variations: null,
  detected_mode: null,
  why_good_fit: null,
  evaluation: { clarity: 9, professionalism: 8, personalization: null, suggestion: "Add a clear next step." },
  secrets_redacted: null,
  integrity_findings: [],
  unchanged: null,
};

// Reliability stage 4: what the server returns when its word rules find something (backend/writing_integrity.py).
const generateWithFindings = {
  ...generateResult,
  output: "Subject: Application for Field Supervisor\n\nDear Hiring Team,\n\nI am fluent in both Hindi and English and have led field teams for 6 years.\n\nBest regards,",
  evaluation: { clarity: 9, professionalism: 9, personalization: 8, suggestion: null },
  integrity_findings: [
    {
      kind: "figure", severity: "high", certainty: "confirmed_difference",
      message: "The result has 6, which your text does not have, and your text has 5, which the result does not. A figure may have been changed.",
      output_quote: "I am fluent in both Hindi and English and have led field teams for 6 years.",
      source_quote: "5 years leading field interview teams", variation: null,
    },
    {
      kind: "profile_claim", severity: "high", certainty: "unsupported_addition",
      message: "The result says \"fluent\" about you. Your profile and your text do not say that.",
      output_quote: "I am fluent in both Hindi and English and have led field teams for 6 years.",
      source_quote: "5 years leading field interview teams Hindi, English", variation: null,
    },
    {
      kind: "uncertainty", severity: "medium", certainty: "possible_change",
      message: "Your text says \"I think\". The result states it without that doubt.",
      output_quote: null, source_quote: "I think I would fit the role.", variation: null,
    },
  ],
};

// Reliability stage 5: the model returned the text as it was written.
const generateUnchanged = {
  ...generateResult,
  output: "We moved the meeting to 3 pm because two people were travelling.",
  evaluation: { clarity: 9, professionalism: 9, personalization: null, suggestion: null },
  unchanged: true,
};

// ---------- Smart Dictation (synthetic text, except the recorded Stage A live results) ----------

// Recorded live results from Stage A (16 Dec 2026), unchanged. Replaying them calls no AI service.
const stageALive = require("./stage-a-live.json");

const dictationStatus = {
  available: true,
  cleanup_available: true,
  mock: false,
  max_audio_bytes: 3000000,
  max_seconds: 90,
  max_transcript_chars: 5000,
  languages: ["auto", "en", "hi", "hi-en"],
};

const TRANSCRIPTS = {
  correction: "Um we completed seventy interviews actually seventy-five today and we can't promise Friday.",
  ambiguous: "We will finish by Friday, no sorry, we cannot promise Friday. Please request Monday instead.",
  refinement: "Make it shorter and do not mention the incidence rate.",
  hindi: "हमने आज पचहत्तर इंटरव्यू पूरे किए, लेकिन हम शुक्रवार का वादा नहीं कर सकते।",
  hinglish: "Humne aaj seventy-five interviews complete kiye, lekin Friday ka promise nahi kar sakte.",
  filler: "um so the venue is booked uh we still need a caterer and er the invitations go out tomorrow",
  term: "The patient has high blood pleasure so we adjusted the dose",
  conflict: "We will deliver on Friday. I know it. We cannot commit to Friday.",
  loss: "The estimated hall budget is 1,50,000 rupees. Sorry, the revised estimate is 1,75,000 rupees excluding tax.",
  condition: "Pay the blue bill only if signed, sorry, the red bill.",
  multiple: "Um we ordered ninety, sorry, ninety-five chairs from Lotus Textile. The delivery is like on 12 March, I mean, 14 March.",
  "hinglish-correction": "Um meeting Tuesday ko hai, sorry Wednesday ko, aur client ko mat batana.",
  // Returned by gpt-transcribe in the Stage A live test (16 Dec 2026); "No, wait" came back as "I know it".
  stageA2: stageALive.transcription.response.transcript,
  // 1,150 characters: over the 1,000-character refinement limit and fine for the 12,000-character editor.
  long: "We need to keep the reply short. ".repeat(35).trim(),
};

// Answers of POST /api/dictation/cleanup (Phase 4C contract), written by hand. `cleaned` holds routine
// changes only; each suggestion is [words in the transcript, proposed words, category, reason, other words it removes,
// kinds of material change]. The last one (Stage 2, `high_impact`) is there only where the server sets it: the
// speaker's own correction that also changes a "not", a condition, a doubt, a promise, a figure or a date.
// Compared with the server's answers again on 20 Dec 2026 (Stage 2): only `ambiguous` and `condition` carry it.
const CLEANUPS = {
  filler: { cleaned: "So the venue is booked. We still need a caterer, and the invitations go out tomorrow." },
  correction: {
    cleaned: "We completed seventy interviews actually seventy-five today and we can't promise Friday.",
    suggestions: [["seventy interviews actually seventy-five", "seventy-five interviews", "number", "The speaker corrects the number."]],
  },
  term: {
    cleaned: "The patient has high blood pleasure, so we adjusted the dose.",
    suggestions: [["blood pleasure", "blood pressure", "term", "A dose is adjusted for it, so a medical reading is meant."]],
  },
  loss: {
    cleaned: "The estimated hall budget is 1,50,000 rupees. Sorry, the revised estimate is 1,75,000 rupees excluding tax.",
    suggestions: [["The estimated hall budget is 1,50,000 rupees. Sorry, the revised estimate is 1,75,000 rupees", "The revised estimate is 1,75,000 rupees",
      "number", "The speaker revises the amount.", ["estimated", "hall", "budget"]]],
  },
  ambiguous: {
    cleaned: "We will finish by Friday, no sorry, we cannot promise Friday. Please request Monday instead.",
    suggestions: [["We will finish by Friday, no sorry, we cannot promise Friday", "We cannot promise Friday", "commitment", "The speaker takes back the Friday promise.", ["finish"], ["negation"]]],
  },
  // The speaker corrects the bill; the condition spoken with the first version would go with it.
  condition: {
    cleaned: "Pay the blue bill only if signed, sorry, the red bill.",
    suggestions: [["the blue bill only if signed, sorry, the red bill", "the red bill", "condition", "The speaker corrects which bill is meant.",
      ["blue", "only", "if", "signed"], ["condition"]]],
  },
  conflict: {
    cleaned: "We will deliver on Friday. I know it. We cannot commit to Friday.",
    notes: ["\"We will deliver on Friday\" and \"We cannot commit to Friday\" contradict each other. Keep the one you mean."],
  },
  multiple: {
    cleaned: "We ordered ninety, sorry, ninety-five chairs from Lotus Textile. The delivery is like on 12 March, I mean, 14 March.",
    suggestions: [
      ["ninety, sorry, ninety-five chairs", "ninety-five chairs", "number", "The speaker corrects the number."],
      ["is like on", "is on", "filler", "These may be filler words."],
      ["12 March, I mean, 14 March", "14 March", "date", "The speaker corrects the date."],
    ],
    notes: ["\"Lotus Textile\": check the spelling of the name."],
  },
  hinglish: {
    cleaned: "Meeting Tuesday ko hai, sorry Wednesday ko, aur client ko mat batana.",
    suggestions: [["Tuesday ko hai, sorry Wednesday ko", "Wednesday ko hai", "date", "The speaker corrects the day."]],
  },
  hindi: { cleaned: "हमने आज पचहत्तर इंटरव्यू पूरे किए, लेकिन हम शुक्रवार का वादा नहीं कर सकते।" },
};

/** A server answer for `transcript`, with positions found in the two texts. A suggestion that is not there is left out. */
function cleanupAnswer(transcript, { cleaned, suggestions = [], notes = [] }, { prefix = "", mock = false } = {}) {
  const text = prefix + cleaned;
  const anchor = (where, words) => {
    const start = where.toLowerCase().indexOf(words.toLowerCase());
    return start < 0 ? null : { start, end: start + words.length };
  };
  return {
    cleaned_transcript: text,
    review_notes: notes,
    possible_corrections: suggestions.map(([words, proposed, category, reason, alsoRemoves = [], highImpact = null], index) => {
      const original = anchor(transcript, words);
      return {
        id: `c${index + 1}`, original: original ? transcript.slice(original.start, original.end) : words, proposed, category, reason,
        also_removes: alsoRemoves,
        ...(highImpact ? { high_impact: highImpact } : {}),
        anchors: { original, cleaned: anchor(text, words) },
      };
    }).filter((c) => c.anchors.cleaned),
    risk_flags: [],
    secrets_redacted: null,
    mock,
  };
}

const cleanupResult = cleanupAnswer(TRANSCRIPTS.correction, CLEANUPS.correction);

// A "cleaned" text that changes a number and loses a "can't". The server no longer returns such a text;
// the browser must not offer it either.
const cleanupRisky = {
  ...cleanupResult,
  cleaned_transcript: "We completed 75 interviews today and we promise Friday.",
  possible_corrections: [],
};

// Stage 1: the user may have taken a fact back and their words did not say which. It keeps its source and waits for them.
const conversationWaiting = {
  ...conversationRefined,
  reply: "Thank you for your message. I will come back to you on the interviews.",
  facts: conversationInitial.facts.map((fact, index) => (index === 0 ? { ...fact, source: "user", status: "unconfirmed", reason: "unclear_withdrawal" } : fact)),
  warnings: [{
    message: "I couldn't tell whether \"" + conversationInitial.facts[0].text + "\" is wrong or should only be left out of the reply. " +
      "It is kept, but not used as confirmed, until you say which.",
    source: "check",
  }],
};

module.exports = {
  conversationWaiting,
  INITIAL_REPLY, SHORT_REPLY, conversationInitial, conversationRefined, conversationOverridden, conversationGrew,
  conversationUnconfirmed,
  generateResult, generateWithFindings, generateUnchanged,
  dictationStatus, TRANSCRIPTS, CLEANUPS, cleanupAnswer, cleanupResult, cleanupRisky, stageALive,
};
