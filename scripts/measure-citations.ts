/**
 * How often do real model drafts cite things that are not in the evidence?
 *
 * Runs the production brief pipeline (lib/brief-run.ts) on a fixed list of
 * public repos against a local MCP backend, and records every citation in the
 * first draft and in the revised draft. Each draft is scored twice:
 *
 *   live: what the site did until 2026-12-18, brief_eval against the first
 *         1,200 characters (lib/brief-run.ts now passes the same 8,000)
 *   seen: brief_eval against the 8,000 characters the model was shown
 *
 * A citation unverified under "live" but verified under "seen" was in the
 * evidence; the checker just never saw it. Unverified under both means the
 * token is not in anything the model was given.
 *
 *   GITHUB_TOKEN="$(gh auth token)" npx tsx scripts/measure-citations.ts [out.jsonl]
 *
 * Needs OPENAI_API_KEY (Groq) in the env or .env.local. Uses about two model
 * calls per repo and spaces runs to stay under Groq's free-tier minute limit.
 */
import { appendFileSync, existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { runBriefPipeline, type BriefEvalRound } from "../lib/brief-run";
import { callMcpTool } from "../lib/mcp-client";
import { loadEnvLocal, ROOT, startLocalMcp } from "./local-mcp";

const PORT = 3138;
const QUESTION = "What are the biggest risks and open issues right now?";
const LIVE_CHARS = 1200; // what lib/brief-run.ts passed to brief_eval before 2026-12-18
const SEEN_CHARS = 8000; // what lib/brief-run.ts shows the model
const GAP_MS = 60_000;

export const REPOS = [
  "facebook/react", "vercel/next.js", "microsoft/vscode", "python/cpython",
  "rust-lang/rust", "golang/go", "kubernetes/kubernetes", "pytorch/pytorch",
  "huggingface/transformers", "langchain-ai/langchain", "fastapi/fastapi",
  "pallets/flask", "django/django", "nodejs/node", "denoland/deno",
  "oven-sh/bun", "sveltejs/svelte", "vuejs/core", "angular/angular",
  "tailwindlabs/tailwindcss", "colinhacks/zod", "prisma/prisma",
  "supabase/supabase", "astral-sh/uv", "astral-sh/ruff", "pola-rs/polars",
  "apache/airflow", "grafana/grafana", "home-assistant/core", "redis/redis",
];

type Citation = { kind?: string; text?: string; verified?: boolean };
type Scored = { pass?: boolean; scores?: Record<string, number>; citations?: Citation[] };

function truncate(s: string, max: number): string {
  return s.length <= max ? s : `${s.slice(0, max)}\n\n…[truncated]`;
}

async function score(question: string, draft: string, evidence: string): Promise<Scored> {
  const r = await callMcpTool("brief_eval", { question, draft, evidence });
  if (!r.ok) throw new Error(r.error || "brief_eval failed");
  return JSON.parse(r.text) as Scored;
}

/** Pair each citation with its verdict under the live and the seen evidence. */
function mergeCitations(live: Scored, seen: Scored) {
  const seenByText = new Map((seen.citations ?? []).map((c) => [`${c.kind}|${c.text}`, c.verified]));
  return (live.citations ?? []).map((c) => ({
    kind: c.kind,
    text: c.text,
    live: Boolean(c.verified),
    seen: Boolean(seenByText.get(`${c.kind}|${c.text}`)),
  }));
}

async function main(): Promise<void> {
  loadEnvLocal();
  process.env.BRIEF_RUN_MODEL ||= "qwen/qwen3.8-27b";
  if (!process.env.OPENAI_API_KEY) throw new Error("OPENAI_API_KEY missing");
  const out = process.argv[2] || path.join(ROOT, "docs/citation-measurement/runs.jsonl");
  const done = new Set(
    existsSync(out)
      ? readFileSync(out, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l).repo as string)
      : [],
  );

  const child = await startLocalMcp(PORT);
  try {
    for (const repo of REPOS) {
      if (done.has(repo)) continue;
      const rounds: BriefEvalRound[] = [];
      const t0 = Date.now();
      const result = await runBriefPipeline(
        { source: "github", mode: "risks", repo, question: QUESTION },
        { onEval: (r) => rounds.push(r) },
      );
      const scored = [];
      for (const r of rounds) {
        const live = r.eval as Scored;
        const seen = await score(QUESTION, r.draft, truncate(r.evidence, SEEN_CHARS));
        scored.push({
          round: r.round,
          pass: live.pass ?? null,
          scores: live.scores ?? null,
          evidenceChars: r.evidence.length,
          citations: mergeCitations(live, seen),
          draft: r.draft,
        });
      }
      const row = {
        repo,
        model: process.env.BRIEF_RUN_MODEL,
        ok: result.ok,
        error: result.error ?? null,
        steps: result.steps,
        ms: Date.now() - t0,
        // What the model was shown, so citations can be checked by hand later.
        evidenceSeen: rounds[0] ? truncate(rounds[0].evidence, SEEN_CHARS) : null,
        rounds: scored,
      };
      appendFileSync(out, `${JSON.stringify(row)}\n`);
      const c = scored[0]?.citations ?? [];
      console.log(
        `${repo}: ok=${result.ok} rounds=${scored.length} first-draft citations=${c.length}` +
          ` live-unverified=${c.filter((x) => !x.live).length} seen-unverified=${c.filter((x) => !x.seen).length}` +
          (result.error ? ` error=${result.error.slice(0, 80)}` : ""),
      );
      await sleep(GAP_MS);
    }
  } finally {
    child.kill("SIGTERM");
  }
  console.log(`wrote ${out}; LIVE_CHARS=${LIVE_CHARS} SEEN_CHARS=${SEEN_CHARS}`);
}

void main().catch((e) => {
  console.error(e);
  process.exit(1);
});
