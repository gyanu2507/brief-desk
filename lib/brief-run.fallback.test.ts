import assert from "node:assert/strict";
import { spawn, type ChildProcess } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { runBriefPipeline } from "./brief-run";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PORT = 3131;
const FAKE_MODEL = "http://fake-model.test/v1";
const QUESTION = "Why does checkout fail on a blank promo code?";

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

const daily = (model: string, wait: string) =>
  `Rate limit reached for model \`${model}\` in organization \`org_abc\` service tier \`on_demand\` on tokens per day (TPD): Limit 200000, Used 199737, Requested 2462. Please try again in ${wait}.`;
const perMinute = (model: string) =>
  `Rate limit reached for model \`${model}\` in organization \`org_abc\` service tier \`on_demand\` on output tokens per minute (OTPM): Limit 2000, Used 1900, Requested 550. Please try again in 0.2s.`;

type Reply = { status: 200; content: string } | { status: 429; message: string };

/** Answer model calls per requested model id; record which model each call asked for. */
function stubModels(replies: Record<string, Reply[]>): { asked: string[]; restore: () => void } {
  const real = globalThis.fetch;
  const asked: string[] = [];
  const seen: Record<string, number> = {};
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    if (!url.startsWith(FAKE_MODEL)) return real(input, init);
    const { model } = JSON.parse(String(init?.body)) as { model: string };
    asked.push(model);
    const list = replies[model] ?? [{ status: 429, message: `no stub for ${model}` }];
    const r = list[Math.min((seen[model] = (seen[model] ?? -1) + 1), list.length - 1)];
    const body = r.status === 200
      ? { choices: [{ message: { content: r.content }, finish_reason: "stop" }] }
      : { error: { message: r.message } };
    return new Response(JSON.stringify(body), { status: r.status, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
  return { asked, restore: () => { globalThis.fetch = real; } };
}

async function withEnv<T>(env: Record<string, string>, fn: () => Promise<T>): Promise<T> {
  const saved = { ...process.env };
  Object.assign(process.env, {
    MCP_URL: `http://127.0.0.1:${PORT}/mcp`,
    OPENAI_API_KEY: "test-key",
    OPENAI_BASE_URL: FAKE_MODEL,
    BRIEF_RUN_MODEL: "main-model",
    BRIEF_RUN_FALLBACK_MODEL: "fallback-model",
    ...env,
  });
  try {
    return await fn();
  } finally {
    process.env = saved;
  }
}

let child: ChildProcess;
test.before(async () => {
  child = await startLocalMcp();
});
test.after(() => {
  child?.kill("SIGTERM");
});

test("a daily-capped main model hands the draft and the revision to the fallback", { timeout: 60_000 }, async () => {
  const stub = stubModels({
    "main-model": [{ status: 429, message: daily("main-model", "1h47m12s") }],
    "fallback-model": [{ status: 200, content: "Plan: corpus · general · none\n\nIt is fine." }],
  });
  try {
    const t0 = Date.now();
    const result = await withEnv({}, () => runBriefPipeline({ source: "corpus", question: QUESTION }));
    assert.equal(result.ok, true, result.error);
    // The capped model is asked once, not retried, and the revise call skips it.
    assert.deepEqual(stub.asked, ["main-model", "fallback-model", "fallback-model"]);
    assert.equal(result.observability?.modelUsage?.model, "fallback-model");
    assert.equal(result.observability?.modelUsage?.fallbackFrom, "main-model");
    assert.ok(Date.now() - t0 < 5_000, "no backoff sleeps on a daily cap");
  } finally {
    stub.restore();
  }
});

test("with both models capped the run fails fast and names the shorter wait", { timeout: 60_000 }, async () => {
  const stub = stubModels({
    "main-model": [{ status: 429, message: daily("main-model", "1h47m12s") }],
    "fallback-model": [{ status: 429, message: daily("fallback-model", "12m3s") }],
  });
  try {
    const t0 = Date.now();
    const result = await withEnv({}, () => runBriefPipeline({ source: "corpus", question: QUESTION }));
    assert.equal(result.ok, false);
    assert.equal(result.errorCategory, "daily_limit");
    assert.match(result.error || "", /about 12 minutes/);
    assert.doesNotMatch(result.error || "", /org_/);
    assert.deepEqual(stub.asked, ["main-model", "fallback-model"]);
    assert.ok(Date.now() - t0 < 5_000, "no backoff sleeps on a daily cap");
  } finally {
    stub.restore();
  }
});

test("a per-minute limit is retried on the main model, not handed to the fallback", { timeout: 60_000 }, async () => {
  const stub = stubModels({
    "main-model": [
      { status: 429, message: perMinute("main-model") },
      { status: 200, content: "Plan: corpus · general · none\n\nIt is fine." },
    ],
    "fallback-model": [{ status: 200, content: "should not be used" }],
  });
  try {
    const result = await withEnv({}, () => runBriefPipeline({ source: "corpus", question: QUESTION }));
    assert.equal(result.ok, true, result.error);
    assert.ok(!stub.asked.includes("fallback-model"), stub.asked.join(","));
    assert.equal(result.observability?.modelUsage?.fallbackFrom, undefined);
  } finally {
    stub.restore();
  }
});

test("BRIEF_RUN_FALLBACK_MODEL=none turns the fallback off", { timeout: 60_000 }, async () => {
  const stub = stubModels({
    "main-model": [{ status: 429, message: daily("main-model", "1h47m12s") }],
  });
  try {
    const result = await withEnv({ BRIEF_RUN_FALLBACK_MODEL: "none" }, () =>
      runBriefPipeline({ source: "corpus", question: QUESTION }),
    );
    assert.equal(result.errorCategory, "daily_limit");
    assert.match(result.error || "", /about 2 hours/);
    assert.deepEqual(stub.asked, ["main-model"]);
  } finally {
    stub.restore();
  }
});
