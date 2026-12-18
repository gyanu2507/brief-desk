#!/usr/bin/env python3
"""Summarize docs/citation-measurement/runs.jsonl (from scripts/measure-citations.ts).

Each citation in a draft falls in one bucket:

  verified        found by the live check (first 1,200 characters of evidence)
  cut_off         missed by the live check, but in the 8,000 characters the model saw
  field_name      a dotted JSON path such as gather.security, whose parts are all
                  keys in the evidence: real structure, but not a useful citation
  not_in_evidence none of the above

Pass/fail is also recomputed against the evidence the model saw, to show how
often the 1,200-character cut-off alone fails a draft.

    uv run --frozen python scripts/summarize_citation_runs.py [runs.jsonl]
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brief_desk_mcp.eval_rubric import eval_draft

RUNS = ROOT.parent / "docs" / "citation-measurement" / "runs.jsonl"
QUESTION = "What are the biggest risks and open issues right now?"
_DOTTED = re.compile(r"^[A-Za-z_][\w]*(\.[A-Za-z_][\w]*)+$")


def bucket(c: dict, evidence: str) -> str:
    if c["live"]:
        return "verified"
    if c["seen"]:
        return "cut_off"
    text = c.get("text") or ""
    if (
        c.get("kind") == "code"
        and _DOTTED.match(text)
        and all(f'"{part}"' in evidence for part in text.split("."))
    ):
        return "field_name"
    return "not_in_evidence"


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else RUNS
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    ok = [r for r in rows if r["ok"] and r["rounds"]]

    first = Counter()
    final = Counter()
    briefs_with_missing = {"first": 0, "final": 0}
    revised = changed = 0
    live_pass = seen_pass = 0
    examples = []

    for r in ok:
        ev = r.get("evidenceSeen") or ""
        r1, rlast = r["rounds"][0], r["rounds"][-1]
        b1 = [bucket(c, ev) for c in r1["citations"]]
        bl = [bucket(c, ev) for c in rlast["citations"]]
        first.update(b1)
        final.update(bl)
        briefs_with_missing["first"] += "not_in_evidence" in b1
        briefs_with_missing["final"] += "not_in_evidence" in bl
        for c, b in zip(rlast["citations"], bl):
            if b == "not_in_evidence":
                examples.append((r["repo"], c["kind"], c["text"]))
        if len(r["rounds"]) > 1:
            revised += 1
            changed += r["rounds"][1]["draft"].strip() != r1["draft"].strip()
        live_pass += bool(r1["pass"])
        seen_pass += bool(eval_draft(QUESTION, r1["draft"], ev)["pass"])

    n = len(ok)

    def share(counter: Counter) -> dict:
        total = sum(counter.values()) or 1
        return {
            k: {"n": counter[k], "pct": round(100 * counter[k] / total, 1)}
            for k in ("verified", "cut_off", "field_name", "not_in_evidence")
        } | {"total": sum(counter.values())}

    summary = {
        "runs": len(rows),
        "ok": n,
        "failed": [
            {"repo": r["repo"], "error": r["error"]} for r in rows if not r["ok"]
        ],
        "first_draft": share(first),
        "final_draft": share(final),
        "briefs_with_not_in_evidence": briefs_with_missing,
        "first_draft_pass": {"live": live_pass, "against_seen_evidence": seen_pass},
        "revised": revised,
        "revision_changed_draft": changed,
        "not_in_evidence_final": examples,
    }
    out = path.with_name("summary.json")
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print(
        json.dumps(
            {k: v for k, v in summary.items() if k != "not_in_evidence_final"}, indent=2
        )
    )
    print(
        f"\n{len(examples)} not-in-evidence citations in final drafts (listed in {out.name})"
    )


if __name__ == "__main__":
    main()
