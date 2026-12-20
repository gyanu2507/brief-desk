import type { ModelUsage } from "./run-observability";

/**
 * Groq's free tier has per-minute caps (waits of seconds) and per-day caps
 * (waits of hours). Quotas are per model, so a daily cap on one model does not
 * stop another one.
 */
export type RateLimitInfo = {
  scope: "day" | "minute" | null;
  retryAfterMs: number | null;
};

export const DEFAULT_FALLBACK_MODEL = "openai/gpt-oss-20b";

export function parseRateLimit(message: string): RateLimitInfo {
  const m = message.toLowerCase();
  const scope = /per day|\((?:tpd|rpd)\)/.test(m)
    ? "day"
    : /per minute|\((?:tpm|rpm|otpm|itpm)\)/.test(m)
      ? "minute"
      : null;
  return { scope, retryAfterMs: parseWait(m) };
}

function parseWait(m: string): number | null {
  const match = /try again in ((?:[\d.]+(?:h|ms|m|s))+)/.exec(m);
  if (!match) return null;
  const unit: Record<string, number> = { h: 3_600_000, m: 60_000, s: 1000, ms: 1 };
  let total = 0;
  for (const [, n, u] of match[1].matchAll(/([\d.]+)(h|ms|m|s)/g)) {
    total += Number(n) * unit[u];
  }
  return Math.round(total);
}

export function formatWait(ms: number | null): string {
  if (ms == null) return "a few hours at most";
  if (ms < 60_000) return "under a minute";
  const minutes = Math.round(ms / 60_000);
  if (minutes < 60) return `about ${minutes} minute${minutes === 1 ? "" : "s"}`;
  const hours = Math.round(minutes / 60);
  return `about ${hours} hour${hours === 1 ? "" : "s"}`;
}

/** The model to use once the main one is out of daily quota, or null for none. */
export function resolveFallbackModel(raw: string | undefined, primary: string): string | null {
  const id = (raw?.trim() || DEFAULT_FALLBACK_MODEL).replace(/^openai:/i, "");
  if (/^(none|off|false|0)$/i.test(id) || id === primary) return null;
  return id;
}

export function modelSummary(usage: ModelUsage): string {
  const note = usage.fallbackFrom ? ` (fallback: ${usage.fallbackFrom} is out of daily quota)` : "";
  return `model ${usage.model}${note} · ${usage.calls} call(s)`;
}
