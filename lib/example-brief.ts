/** A captured real run, shown before a visitor runs anything themselves. */

import { parseGrounding, type BriefGrounding } from "./citations";
import { parseEvalView, type EvalView } from "./eval-display";
import { formatBriefMarkdown } from "./format-brief";

export type ExampleBriefView = {
  question: string;
  caption: string;
  markdown: string;
  grounding: BriefGrounding | null;
  evalView: EvalView | null;
};

type ExampleBriefFile = {
  capturedAt?: unknown;
  model?: unknown;
  input?: { source?: unknown; mode?: unknown; repo?: unknown; question?: unknown };
  ms?: unknown;
  answer?: unknown;
  eval?: unknown;
};

function str(v: unknown): string {
  return typeof v === "string" ? v.trim() : "";
}

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
}

export function toExampleBriefView(file: unknown): ExampleBriefView | null {
  if (!file || typeof file !== "object") return null;
  const f = file as ExampleBriefFile;
  const question = str(f.input?.question);
  const answer = str(f.answer);
  if (!question || !answer) return null;

  const date = formatDate(str(f.capturedAt));
  const seconds = typeof f.ms === "number" ? `${(f.ms / 1000).toFixed(1)} s` : "";
  const caption = [
    date ? `Real run on ${date}` : "Real run",
    str(f.input?.repo),
    str(f.input?.mode),
    str(f.model),
    seconds,
  ]
    .filter(Boolean)
    .join(" · ");

  return {
    question,
    caption,
    markdown: formatBriefMarkdown(answer),
    grounding: parseGrounding(f.eval),
    evalView: parseEvalView(f.eval),
  };
}
