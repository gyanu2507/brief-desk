/**
 * Prompt for the revise step. Before this, the model only heard "revise
 * using the evidence" and had to guess which citations failed, so it often
 * repeated the same broken link.
 */

const MAX_LISTED = 8;

type EvalCitation = { text?: unknown; verified?: unknown; suggestion?: unknown };

export function revisionPrompt(question: string, draft: string, evalObj: unknown): string {
  const parts = [
    `${question}\n\nRevise this draft using the evidence. Keep citations that appear in the evidence pack.`,
  ];
  if (evalObj && typeof evalObj === "object") {
    const e = evalObj as { citations?: unknown; revisions?: unknown };
    const citations = Array.isArray(e.citations) ? (e.citations as EvalCitation[]) : [];
    const bad = citations.filter((c) => c && c.verified === false && typeof c.text === "string");
    const suggestions = bad.map((c) => (typeof c.suggestion === "string" ? c.suggestion : ""));
    if (bad.length) {
      const lines = bad.slice(0, MAX_LISTED).map((c, i) => {
        const hint = suggestions[i] ? ` (the evidence has ${suggestions[i]})` : "";
        return `- ${c.text}${hint}`;
      });
      parts.push(`These citations are not in the evidence. Fix or remove each one:\n${lines.join("\n")}`);
    }
    const revisions = Array.isArray(e.revisions) ? e.revisions : [];
    const other = revisions.filter(
      (r): r is string =>
        typeof r === "string" &&
        r !== "Ship as-is." &&
        !r.startsWith("Replace unverified citations") &&
        !suggestions.some((s) => s && r.includes(s)),
    );
    if (other.length) parts.push(`Also:\n${other.map((r) => `- ${r}`).join("\n")}`);
  }
  parts.push(`Draft:\n${draft}`);
  return parts.join("\n\n");
}
