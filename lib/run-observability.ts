import { CANCELLED_MESSAGE, TIMEOUT_MESSAGE } from "./abort";
import { formatWait, parseRateLimit } from "./model-limits";

export type ErrorCategory =
  | "cancelled"
  | "timeout"
  | "validation"
  | "mcp"
  | "model"
  | "rate_limit"
  | "daily_limit"
  | "network"
  | "unknown";

export type ToolTiming = {
  tool: string;
  ms: number;
  ok: boolean;
  error?: string;
};

export type ModelUsage = {
  model: string;
  calls: number;
  promptChars: number;
  completionChars: number;
  ms: number;
  /** Set when the main model was out of daily quota and this one wrote the brief. */
  fallbackFrom?: string;
};

export type RunObservability = {
  runId: string;
  toolTimings: ToolTiming[];
  modelUsage: ModelUsage | null;
  errorCategory?: ErrorCategory;
};

export function newRunId(): string {
  const stamp = Date.now().toString(36);
  // Web Crypto works in the browser and in Node, so client components can
  // import this module without pulling node:crypto into the bundle.
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(4));
  const rand = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `br_${stamp}_${rand}`;
}

export function categorizeError(message: string | undefined | null): ErrorCategory {
  const m = (message || "").toLowerCase();
  if (!m) return "unknown";
  if (m === CANCELLED_MESSAGE.toLowerCase() || /cancel/.test(m)) return "cancelled";
  if (m === TIMEOUT_MESSAGE.toLowerCase() || /timed out|timeout/.test(m)) return "timeout";
  if (/required|too long|invalid|must be/.test(m)) return "validation";
  if (parseRateLimit(m).scope === "day") return "daily_limit";
  if (/rate limit|try again|429/.test(m)) return "rate_limit";
  if (/mcp|tool |json-rpc|orchestrate|brief_/.test(m)) return "mcp";
  if (/draft|model|openai|groq|empty content/.test(m)) return "model";
  if (/fetch failed|econn|enotfound|network|socket/.test(m)) return "network";
  return "unknown";
}

export function actionableErrorMessage(
  category: ErrorCategory,
  detail: string,
  runId?: string,
): string {
  const suffix = runId ? ` (run ${runId})` : "";
  switch (category) {
    case "cancelled":
      return `Run cancelled.${suffix}`;
    case "timeout":
      return `A tool or model call timed out. Retry once, or narrow the source.${suffix}`;
    case "rate_limit":
      return `Model rate limit hit. Wait a few seconds, then Retry.${suffix}`;
    case "daily_limit":
      return `The free model's daily quota is used up. It frees up in ${formatWait(parseRateLimit(detail).retryAfterMs)}.${suffix}`;
    case "validation":
      return `Input failed validation: ${detail}${suffix}`;
    case "mcp":
      return `MCP tool failed: ${detail} Check MCP health, then Retry.${suffix}`;
    case "model":
      return `Draft model failed: ${detail}${suffix}`;
    case "network":
      return `Network error talking to MCP or the model: ${detail}${suffix}`;
    default:
      return `${detail || "brief-run failed"}${suffix}`;
  }
}

export function logRunEvent(
  event: string,
  fields: Record<string, unknown>,
): void {
  // Structured one-line JSON for hosts that scrape stdout.
  console.log(
    JSON.stringify({
      ts: new Date().toISOString(),
      service: "brief-desk",
      event,
      ...fields,
    }),
  );
}
