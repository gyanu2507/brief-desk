#!/usr/bin/env python3
"""Measure brief_eval's citation checker on the seeded citation benchmark.

Reads tests/golden/citation_cases.json (built by make_citation_cases.py) and
runs eval_draft on every case. For each labeled citation it finds the row the
checker extracted with the same text and reads its `verified` flag.

- A fake citation is caught when the checker marks it unverified.
- A real citation is a false alarm when the checker marks it unverified.
- At the case level, a clean draft should pass and a draft with a fake should fail.
  A faked draft can also fail for another reason while its fake is marked
  verified. Those are counted apart, as failed_by_side_effect.

Prints a summary and writes tests/golden/citation_results.json, which
tests/test_citation_benchmark.py compares against. Pass --check to compare
without writing.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brief_desk_mcp.eval_rubric import eval_draft  # noqa: E402

CASES = ROOT / "tests" / "golden" / "citation_cases.json"
RESULTS = ROOT / "tests" / "golden" / "citation_results.json"


def _rate(hit: int, n: int) -> float | None:
    return round(hit / n, 3) if n else None


def measure(cases: list[dict]) -> dict:
    fake_by_type: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # caught, total
    real = [0, 0]  # verified, total
    case_rows = []
    missed_fakes, false_alarms = [], []

    for case in cases:
        result = eval_draft(case["question"], case["draft"], case["evidence"])
        by_text = {c["text"].lower(): c for c in result["citations"]}
        for label in case["citations"]:
            row = by_text.get(label["text"].lower())
            verified = bool(row and row.get("verified"))
            if label["real"]:
                real[1] += 1
                real[0] += verified
                if not verified:
                    false_alarms.append({"case": case["id"], "text": label["text"], "extracted": row is not None})
            else:
                bucket = fake_by_type[label["kind"]]
                bucket[1] += 1
                bucket[0] += not verified
                if verified:
                    missed_fakes.append({"case": case["id"], "type": label["kind"], "text": label["text"]})
        fake_verified = any(
            bool((by_text.get(lb["text"].lower()) or {}).get("verified")) for lb in case["citations"] if not lb["real"]
        )
        case_rows.append(
            {"id": case["id"], "expect_pass": case["expect_pass"], "pass": result["pass"], "fake_verified": fake_verified}
        )

    clean = [r for r in case_rows if r["expect_pass"]]
    faked = [r for r in case_rows if not r["expect_pass"]]
    fakes_caught = sum(c for c, _ in fake_by_type.values())
    fakes_total = sum(n for _, n in fake_by_type.values())
    return {
        "cases": len(cases),
        "clean_cases": len(clean),
        "fake_cases": len(faked),
        "fake_citations_caught": fakes_caught,
        "fake_citations_total": fakes_total,
        "fake_detection_rate": _rate(fakes_caught, fakes_total),
        "fake_detection_by_type": {
            k: {"caught": c, "total": n, "rate": _rate(c, n)} for k, (c, n) in sorted(fake_by_type.items())
        },
        "real_citations_verified": real[0],
        "real_citations_total": real[1],
        "false_alarm_rate": _rate(real[1] - real[0], real[1]),
        "clean_drafts_passed": sum(r["pass"] for r in clean),
        "fake_drafts_failed": sum(not r["pass"] for r in faked),
        "fake_drafts_failed_by_side_effect": sum(not r["pass"] and r["fake_verified"] for r in faked),
        "case_accuracy": _rate(sum(r["pass"] for r in clean) + sum(not r["pass"] for r in faked), len(case_rows)),
        "missed_fakes": missed_fakes,
        "false_alarms": false_alarms,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with the saved results instead of writing them")
    args = parser.parse_args()

    report = measure(json.loads(CASES.read_text(encoding="utf-8")))
    print(
        f"{report['cases']} cases. Fake citations caught: {report['fake_citations_caught']}/{report['fake_citations_total']} "
        f"({report['fake_detection_rate']}). Real citations flagged: "
        f"{report['real_citations_total'] - report['real_citations_verified']}/{report['real_citations_total']}. "
        f"Case accuracy {report['case_accuracy']} (clean passed {report['clean_drafts_passed']}/{report['clean_cases']}, "
        f"faked failed {report['fake_drafts_failed']}/{report['fake_cases']}, "
        f"{report['fake_drafts_failed_by_side_effect']} of them with the fake still marked verified)."
    )
    for kind, row in report["fake_detection_by_type"].items():
        print(f"  {kind:<24} caught {row['caught']}/{row['total']}")
    if args.check:
        saved = json.loads(RESULTS.read_text(encoding="utf-8"))
        if saved != report:
            print("results differ from tests/golden/citation_results.json; rerun without --check to update")
            return 1
        return 0
    RESULTS.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
