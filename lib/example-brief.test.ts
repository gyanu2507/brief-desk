import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { toExampleBriefView } from "./example-brief";

const FILE = {
  capturedAt: "2026-12-18T18:30:00Z",
  model: "qwen/qwen3.8-27b",
  input: { source: "github", mode: "risks", repo: "facebook/react", question: "What are the biggest risks?" },
  ms: 9400,
  steps: ["brief_orchestrate", "draft", "brief_eval"],
  answer: "Plan: risks · facebook/react\n\nRisks\n- Open issue #1 is old.",
  eval: {
    pass: true,
    scores: { groundedness: 0.9, completeness: 0.8, citation: 1, overall: 88 },
    citations: [{ kind: "issue", text: "#1", verified: true }],
    warnings: [],
    evidence_links: [],
  },
};

test("toExampleBriefView builds the question, caption and panels", () => {
  const v = toExampleBriefView(FILE);
  assert.ok(v);
  assert.equal(v.question, "What are the biggest risks?");
  assert.equal(v.caption, "Real run on 18 Dec 2026 · facebook/react · risks · qwen/qwen3.8-27b · 9.4 s");
  assert.match(v.markdown, /\*\*Plan:\*\* risks · facebook\/react/);
  assert.equal(v.grounding?.verifiedCount, 1);
  assert.equal(v.evalView?.pass, true);
});

test("toExampleBriefView rejects a file without an answer or question", () => {
  assert.equal(toExampleBriefView(null), null);
  assert.equal(toExampleBriefView({ ...FILE, answer: "" }), null);
  assert.equal(toExampleBriefView({ ...FILE, input: { source: "github" } }), null);
});

test("the bundled example brief is a valid capture", () => {
  const raw = JSON.parse(readFileSync(new URL("./example-brief.json", import.meta.url), "utf8"));
  const v = toExampleBriefView(raw);
  assert.ok(v, "lib/example-brief.json should parse");
  assert.ok(v.markdown.length > 200, "answer should be a real brief");
  assert.ok(v.grounding && v.grounding.citations.length > 0, "example should carry citations");
});
