import assert from "node:assert/strict";
import { spawn, type ChildProcess } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { runBriefPipeline, type BriefEvalRound } from "./brief-run";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PORT = 3129;
const FAKE_MODEL = "http://fake-model.test/v1";

async function startLocalMcp(): Promise<ChildProcess> {
  const child = spawn("uv", ["run", "python", "-m", "brief_desk_mcp"], {
    cwd: path.join(ROOT, "backend"),
    env: { ...process.env, MCP_PORT: String(PORT), PORT: String(PORT), HOST: "127.0.0.1" },
    stdio: ["ignore", "pipe", "pipe"],
  });
  for (let i = 0; i < 80; i++) {
    await sleep(150);
    try {
      if ((await fetch(`http://127.0.0.1:${PORT}/health`)).ok) return child;
    } catch {
      // booting
    }
  }
  child.kill("SIGTERM");
  throw new Error("local Python MCP failed to start");
}

type Draft = string | ((evidenceShown: string, prompt: string) => string);

/** Answer model calls with canned drafts; pass every other request through. */
function stubModel(drafts: Draft[]): () => void {
  const real = globalThis.fetch;
  let i = 0;
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (!url.startsWith(FAKE_MODEL)) return real(input, init);
    const body = JSON.parse(String(init?.body)) as { messages: Array<{ content: string }> };
    const user = body.messages[body.messages.length - 1].content;
    const shown = user.split("Evidence pack (JSON/text):\n")[1] ?? "";
    const d = drafts[Math.min(i++, drafts.length - 1)];
    const content = typeof d === "function" ? d(shown, user) : d;
    return new Response(
      JSON.stringify({ choices: [{ message: { content }, finish_reason: "stop" }] }),
      { status: 200, headers: { "content-type": "application/json" } },
    );
  }) as typeof fetch;
  return () => {
    globalThis.fetch = real;
  };
}

test("onEval reports the first draft's eval and the revised one", { timeout: 60_000 }, async () => {
  const child = await startLocalMcp();
  const saved = { ...process.env };
  Object.assign(process.env, {
    MCP_URL: `http://127.0.0.1:${PORT}/mcp`,
    OPENAI_API_KEY: "test-key",
    OPENAI_BASE_URL: FAKE_MODEL,
    BRIEF_RUN_MODEL: "fake-model",
  });
  // No citations at all, so the first eval fails and the pipeline revises.
  const restore = stubModel(["Plan: corpus · general · none\n\nIt is fine.", "Plan: corpus\n\nStill fine."]);
  const rounds: BriefEvalRound[] = [];
  try {
    const result = await runBriefPipeline(
      { source: "corpus", question: "Why does checkout fail on a blank promo code?" },
      { onEval: (r) => rounds.push(r) },
    );
    assert.equal(result.ok, true, result.error);
    assert.deepEqual(
      rounds.map((r) => r.round),
      [1, 2],
    );
    assert.equal(rounds[0].draft, "Plan: corpus · general · none\n\nIt is fine.");
    assert.equal(rounds[1].draft, "Plan: corpus\n\nStill fine.");
    for (const r of rounds) {
      assert.ok(r.evidence.length > 0, "evidence should be the full gathered pack");
      assert.equal(typeof r.eval, "object");
      assert.equal((r.eval as { pass?: boolean }).pass, false);
    }
  } finally {
    restore();
    process.env = saved;
    child.kill("SIGTERM");
  }
});

const LATE_URL = "https://github.com/acme/widget/issues/42";
// Evidence where the only citable URL sits well past character 1,200.
const LONG_EVIDENCE = JSON.stringify({
  gather: { notes: "Widget checkout notes. ".repeat(80), links: [LATE_URL] },
});

/** Serve brief_orchestrate from LONG_EVIDENCE; other MCP calls reach the real backend. */
function stubOrchestrate(): () => void {
  const real = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const body = typeof init?.body === "string" ? init.body : "";
    if (body.includes('"tools/call"') && body.includes('"brief_orchestrate"')) {
      const id = (JSON.parse(body) as { id: number }).id;
      return new Response(
        JSON.stringify({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text: LONG_EVIDENCE }] } }),
        { status: 200, headers: { "content-type": "application/json" } },
      );
    }
    return real(input, init);
  }) as typeof fetch;
  return () => {
    globalThis.fetch = real;
  };
}

test("brief_eval checks citations against all the evidence the model was shown", { timeout: 60_000 }, async () => {
  assert.ok(LONG_EVIDENCE.indexOf(LATE_URL) > 1200);
  const child = await startLocalMcp();
  const saved = { ...process.env };
  Object.assign(process.env, {
    MCP_URL: `http://127.0.0.1:${PORT}/mcp`,
    OPENAI_API_KEY: "test-key",
    OPENAI_BASE_URL: FAKE_MODEL,
    BRIEF_RUN_MODEL: "fake-model",
  });
  const restoreMcp = stubOrchestrate();
  const restoreModel = stubModel([
    (shown) => {
      assert.ok(shown.includes(LATE_URL), "the model should be shown the late URL");
      return `Plan: github · risks · acme/widget\n\nThe open bug is tracked in ${LATE_URL}.`;
    },
  ]);
  const rounds: BriefEvalRound[] = [];
  try {
    const result = await runBriefPipeline(
      { source: "github", mode: "risks", repo: "acme/widget", question: "What are the biggest risks?" },
      { onEval: (r) => rounds.push(r) },
    );
    assert.equal(result.ok, true, result.error);
    const citations = (rounds[0].eval as { citations?: Array<{ text: string; verified: boolean }> }).citations ?? [];
    const c = citations.find((x) => x.text === LATE_URL);
    assert.ok(c, `expected ${LATE_URL} among ${JSON.stringify(citations)}`);
    assert.equal(c.verified, true, "a URL the model was shown should verify");
  } finally {
    restoreModel();
    restoreMcp();
    process.env = saved;
    child.kill("SIGTERM");
  }
});

test("the revise prompt names the cut-down link and the evidence link it meant", { timeout: 60_000 }, async () => {
  const cut = "https://github.com/acme/widget/issues/4";
  const child = await startLocalMcp();
  const saved = { ...process.env };
  Object.assign(process.env, {
    MCP_URL: `http://127.0.0.1:${PORT}/mcp`,
    OPENAI_API_KEY: "test-key",
    OPENAI_BASE_URL: FAKE_MODEL,
    BRIEF_RUN_MODEL: "fake-model",
  });
  const restoreMcp = stubOrchestrate();
  let revisePrompt = "";
  const restoreModel = stubModel([
    `Plan: github · risks · acme/widget\n\nThe open bug is tracked in ${cut}.`,
    (_shown, prompt) => {
      revisePrompt = prompt;
      return `Plan: github · risks · acme/widget\n\nThe open bug is tracked in ${LATE_URL}.`;
    },
  ]);
  const rounds: BriefEvalRound[] = [];
  try {
    const result = await runBriefPipeline(
      { source: "github", mode: "risks", repo: "acme/widget", question: "What are the biggest risks?" },
      { onEval: (r) => rounds.push(r) },
    );
    assert.equal(result.ok, true, result.error);
    assert.equal(rounds.length, 2);
    assert.ok(revisePrompt.includes(`- ${cut} (the evidence has ${LATE_URL})`), revisePrompt.slice(0, 600));
    assert.equal((rounds[1].eval as { pass?: boolean }).pass, true);
  } finally {
    restoreModel();
    restoreMcp();
    process.env = saved;
    child.kill("SIGTERM");
  }
});
