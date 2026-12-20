import assert from "node:assert/strict";
import { test } from "node:test";
import { CANCELLED_MESSAGE, TIMEOUT_MESSAGE } from "./abort";
import {
  actionableErrorMessage,
  categorizeError,
  newRunId,
} from "./run-observability";

test("newRunId is stable-prefixed and unique", () => {
  const a = newRunId();
  const b = newRunId();
  assert.match(a, /^br_/);
  assert.notEqual(a, b);
});

test("categorizeError maps known failure classes", () => {
  assert.equal(categorizeError(CANCELLED_MESSAGE), "cancelled");
  assert.equal(categorizeError(TIMEOUT_MESSAGE), "timeout");
  assert.equal(categorizeError("Rate limit reached"), "rate_limit");
  assert.equal(categorizeError("MCP orchestrate failed"), "mcp");
  assert.equal(categorizeError("draft model returned empty content"), "model");
});

test("actionableErrorMessage includes run id", () => {
  const msg = actionableErrorMessage("timeout", TIMEOUT_MESSAGE, "br_test");
  assert.match(msg, /timed out/i);
  assert.match(msg, /br_test/);
});

test("a daily cap is its own category and says roughly when it frees up", () => {
  const raw =
    "Rate limit reached for model `qwen/qwen3.8-27b` in organization `org_abc` service tier `on_demand` on tokens per day (TPD): Limit 200000, Used 199737, Requested 2462. Please try again in 1h47m12.3s.";
  assert.equal(categorizeError(raw), "daily_limit");
  assert.equal(categorizeError("Rate limit reached ... output tokens per minute (OTPM) ... try again in 6s"), "rate_limit");
  const msg = actionableErrorMessage("daily_limit", raw, "br_test");
  assert.match(msg, /daily/i);
  assert.match(msg, /about 2 hours/);
  assert.doesNotMatch(msg, /org_|Retry\b.*seconds/);
  assert.match(msg, /br_test/);
});
