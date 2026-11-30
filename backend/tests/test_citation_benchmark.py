"""Seeded citation benchmark: fixed cases, fixed measured results.

The cases come from scripts/make_citation_cases.py and the numbers from
scripts/run_citation_benchmark.py. Both are checked in. If the checker in
eval_rubric.py changes what it catches, test_results_match_saved fails until
the results file is regenerated, so the change shows up in review.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cases_match_generator():
    saved = json.loads((GOLDEN / "citation_cases.json").read_text(encoding="utf-8"))
    assert saved == _load("make_citation_cases").build()


def _citable(pack: dict) -> set[str]:
    """Every citation token the pack actually supports."""
    items = pack["issues_and_prs"]["items"]
    out = {pack["repo"], pack["url"]}
    out |= {f"#{i['number']}" for i in items} | {i["url"] for i in items}
    out |= {r["url"] for r in pack["releases"]["items"]}
    out |= {line[3:-1] for line in pack["readme"].splitlines() if line.startswith("- `")}
    return out


def test_every_case_has_labels():
    cases = json.loads((GOLDEN / "citation_cases.json").read_text(encoding="utf-8"))
    assert len(cases) >= 40
    for case in cases:
        fakes = [c for c in case["citations"] if not c["real"]]
        assert len(fakes) == (0 if case["expect_pass"] else 1)
        citable = _citable(json.loads(case["evidence"]))
        for label in case["citations"]:
            assert label["text"] in case["draft"]
            assert (label["text"] in citable) is label["real"], (case["id"], label)


def test_results_match_saved():
    cases = json.loads((GOLDEN / "citation_cases.json").read_text(encoding="utf-8"))
    saved = json.loads((GOLDEN / "citation_results.json").read_text(encoding="utf-8"))
    assert _load("run_citation_benchmark").measure(cases) == saved


def test_no_false_alarms_on_real_citations():
    saved = json.loads((GOLDEN / "citation_results.json").read_text(encoding="utf-8"))
    assert saved["false_alarms"] == []
    assert saved["clean_drafts_passed"] == saved["clean_cases"]
