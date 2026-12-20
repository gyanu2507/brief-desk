import assert from "node:assert/strict";
import { test } from "node:test";
import { DailyCaps, formatWait, modelSummary, parseRateLimit, resolveFallbackModel } from "./model-limits";

const TPD =
  "Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_abc` service tier `on_demand` on tokens per day (TPD): Limit 200000, Used 199737, Requested 2462. Please try again in 1h47m12.3s. Need more tokens?";
const RPD =
  "Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_abc` service tier `on_demand` on requests per day (RPD): Limit 100, Used 100, Requested 1. Please try again in 14m2s.";
const OTPM =
  "Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_abc` service tier `on_demand` on output tokens per minute (OTPM): Limit 2000, Used 1900, Requested 550. Please try again in 6.2s.";

test("daily token and request caps are scoped to the day, with their wait", () => {
  assert.deepEqual(parseRateLimit(TPD), { scope: "day", retryAfterMs: (3600 + 47 * 60 + 12.3) * 1000 });
  assert.deepEqual(parseRateLimit(RPD), { scope: "day", retryAfterMs: (14 * 60 + 2) * 1000 });
});

test("per-minute caps stay per-minute", () => {
  assert.deepEqual(parseRateLimit(OTPM), { scope: "minute", retryAfterMs: 6200 });
  assert.equal(parseRateLimit("Rate limit reached ... tokens per minute (TPM) ... try again in 450ms").retryAfterMs, 450);
});

test("other errors have no scope", () => {
  assert.deepEqual(parseRateLimit("draft failed (500)"), { scope: null, retryAfterMs: null });
});

test("waits read as rough human durations", () => {
  assert.equal(formatWait(30_000), "under a minute");
  assert.equal(formatWait(12 * 60_000 + 3000), "about 12 minutes");
  assert.equal(formatWait(61 * 60_000), "about 1 hour");
  assert.equal(formatWait((3600 + 47 * 60) * 1000), "about 2 hours");
  assert.equal(formatWait(null), "a few hours at most");
});

test("the fallback defaults to gpt-oss-20b and can be switched off", () => {
  assert.equal(resolveFallbackModel(undefined, "qwen/qwen3.8-27b"), "openai/gpt-oss-20b");
  assert.equal(resolveFallbackModel("  ", "qwen/qwen3.8-27b"), "openai/gpt-oss-20b");
  assert.equal(resolveFallbackModel("openai/gpt-oss-120b", "qwen/qwen3.8-27b"), "openai/gpt-oss-120b");
  assert.equal(resolveFallbackModel("none", "qwen/qwen3.8-27b"), null);
  assert.equal(resolveFallbackModel("off", "qwen/qwen3.8-27b"), null);
  // A fallback equal to the main model would only hit the same cap.
  assert.equal(resolveFallbackModel("qwen/qwen3.8-27b", "qwen/qwen3.8-27b"), null);
});

test("the run summary says when the fallback wrote the brief", () => {
  const base = { model: "qwen/qwen3.8-27b", calls: 2, promptChars: 0, completionChars: 0, ms: 0 };
  assert.equal(modelSummary(base), "model qwen/qwen3.8-27b · 2 call(s)");
  assert.equal(
    modelSummary({ ...base, model: "openai/gpt-oss-20b", fallbackFrom: "qwen/qwen3.8-27b" }),
    "model openai/gpt-oss-20b (fallback: qwen/qwen3.8-27b is out of daily quota) · 2 call(s)",
  );
});

test("a remembered cap lasts as long as Groq said, then drops", () => {
  const caps = new DailyCaps();
  caps.note("main", 10 * 60_000, 1_000);
  assert.deepEqual([...caps.active(1_000 + 4 * 60_000)], [["main", 6 * 60_000]]);
  assert.deepEqual([...caps.active(1_000 + 10 * 60_000)], []);
});

test("a cap with no stated wait is remembered for 10 minutes", () => {
  const caps = new DailyCaps();
  caps.note("main", null, 0);
  assert.deepEqual([...caps.active(9 * 60_000)], [["main", 60_000]]);
  assert.deepEqual([...caps.active(10 * 60_000)], []);
});
