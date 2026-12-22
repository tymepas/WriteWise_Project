// Test-only bridge for backend/tests/test_stage0_parity.py. Not part of the application and not bundled.
//
// It loads the browser's dictation helpers exactly as they are (frontend/src/lib/dictation/cleanup.js and
// corrections.js), runs the commands given as JSON on standard input, and prints one JSON result per command.
// Nothing is sent anywhere: the two modules are pure functions without imports.
//
// Exit code 3: this Node.js cannot load the modules (they are written as ES modules in a package without a
// "type" field, which needs Node.js 22.7 or later). The calling test is then skipped, not failed.

let cleanup;
let corrections;
try {
  cleanup = await import(new URL("../../frontend/src/lib/dictation/cleanup.js", import.meta.url));
  corrections = await import(new URL("../../frontend/src/lib/dictation/corrections.js", import.meta.url));
} catch (error) {
  process.stderr.write(String(error?.message || error));
  process.exit(3);
}

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const commands = JSON.parse(Buffer.concat(chunks).toString("utf8"));

function run(command) {
  if (command.op === "riskKind") return command.words.map((word) => cleanup.riskKind(word));
  if (command.op === "forbidden") return command.pairs.map(([source, cleaned]) => cleanup.forbiddenChanges(source, cleaned));
  if (command.op === "accept") {
    // What the review dialog does: place the server's suggestions in one version of the text, then accept each one by itself.
    const placed = corrections.placeSuggestions(command.corrections, command.version, command.text);
    const results = {};
    // Stage 2: a high-impact suggestion is applied only after the second confirmation. `confirmed` says whether the
    // test gives it; without it the text must come back unchanged.
    const options = { confirmed: command.confirmed !== false };
    for (const item of placed) results[item.id] = corrections.decide(command.text, placed, item.id, "accepted", options).text;
    return { placed: placed.map((item) => item.id), highImpact: placed.filter((item) => item.highImpact.length).map((item) => item.id), results };
  }
  throw new Error(`unknown command: ${command.op}`);
}

process.stdout.write(JSON.stringify(commands.map(run)));
