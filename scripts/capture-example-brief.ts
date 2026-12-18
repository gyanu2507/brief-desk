/**
 * Capture the example brief shown on the empty desk (lib/example-brief.json).
 *
 * Runs the production pipeline once against a local MCP backend, the same
 * way /api/brief-run does, and saves the input, answer, eval and timing.
 *
 *   GITHUB_TOKEN="$(gh auth token)" npx tsx scripts/capture-example-brief.ts
 */
import { writeFileSync } from "node:fs";
import path from "node:path";
import { runBriefPipeline, type BriefRunInput } from "../lib/brief-run";
import { loadEnvLocal, ROOT, startLocalMcp } from "./local-mcp";

// Same as the "GitHub · React risks" demo in prompts/ui.json.
const INPUT: BriefRunInput = {
  source: "github",
  mode: "risks",
  repo: "facebook/react",
  question: "What are the biggest risks and open issues right now?",
};

async function main(): Promise<void> {
  loadEnvLocal();
  process.env.BRIEF_RUN_MODEL ||= "qwen/qwen3.8-27b";
  const child = await startLocalMcp(3139);
  try {
    const result = await runBriefPipeline(INPUT);
    if (!result.ok) throw new Error(result.error || "run failed");
    const file = {
      capturedAt: new Date().toISOString(),
      model: process.env.BRIEF_RUN_MODEL,
      input: INPUT,
      ms: result.ms,
      steps: result.steps,
      answer: result.answer,
      eval: result.eval,
    };
    const out = path.join(ROOT, "lib/example-brief.json");
    writeFileSync(out, `${JSON.stringify(file, null, 2)}\n`);
    console.log(`wrote ${out} (${result.steps.join(" > ")}, ${result.ms} ms)`);
  } finally {
    child.kill("SIGTERM");
  }
}

void main().catch((e) => {
  console.error(e);
  process.exit(1);
});
