import assert from "node:assert/strict";
import { test } from "node:test";
import { revisionPrompt } from "./revision-prompt";

const Q = "What are the biggest risks?";
const DRAFT = "Risky. See https://github.com/colinhacks/zod/issues/198.";

test("lists each unverified citation with the evidence link it likely meant", () => {
  const p = revisionPrompt(Q, DRAFT, {
    pass: false,
    citations: [
      {
        text: "https://github.com/colinhacks/zod/issues/198",
        kind: "url",
        verified: false,
        suggestion: "https://github.com/colinhacks/zod/issues/19841",
      },
      { text: "`fooBar()`", kind: "code", verified: false },
      { text: "#12", kind: "issue", verified: true },
    ],
    revisions: [],
  });
  assert.match(
    p,
    /- https:\/\/github\.com\/colinhacks\/zod\/issues\/198 \(the evidence has https:\/\/github\.com\/colinhacks\/zod\/issues\/19841\)/,
  );
  assert.match(p, /- `fooBar\(\)`\n/);
  assert.doesNotMatch(p, /- #12/);
  assert.ok(p.endsWith(`Draft:\n${DRAFT}`));
});

test("passes the eval's other revisions on, without repeats or Ship as-is", () => {
  const p = revisionPrompt(Q, DRAFT, {
    pass: false,
    citations: [
      { text: "https://github.com/oven", kind: "url", verified: false, suggestion: "https://github.com/oven-sh/bun" },
    ],
    revisions: [
      "Replace unverified citations with tokens that appear in the evidence pack.",
      "Replace https://github.com/oven with https://github.com/oven-sh/bun, the matching link in the evidence.",
      "Address more of the user question terms explicitly.",
      "Ship as-is.",
    ],
  });
  assert.match(p, /- Address more of the user question terms explicitly\./);
  assert.doesNotMatch(p, /Ship as-is/);
  assert.equal(p.split("oven-sh/bun").length - 1, 1);
});

test("an eval that isn't JSON leaves the old prompt unchanged", () => {
  assert.equal(
    revisionPrompt(Q, DRAFT, "not json"),
    `${Q}\n\nRevise this draft using the evidence. Keep citations that appear in the evidence pack.\n\nDraft:\n${DRAFT}`,
  );
});

test("lists at most 8 unverified citations", () => {
  const citations = Array.from({ length: 12 }, (_, i) => ({ text: `bad/${i}`, kind: "repo", verified: false }));
  const p = revisionPrompt(Q, DRAFT, { pass: false, citations, revisions: [] });
  assert.match(p, /- bad\/7\n/);
  assert.doesNotMatch(p, /bad\/8/);
});
