"""Unverified links that are a cut-down evidence link get the exact link back."""

import json

from brief_desk_mcp.eval_rubric import eval_draft

QUESTION = "What are the biggest risks for this repo right now?"


def _evidence(*urls: str) -> str:
    return json.dumps({"items": [{"url": u} for u in urls]}, indent=2)


def _draft(*cites: str) -> str:
    body = " ".join(f"See {c} for details." for c in cites)
    return f"The main risk is the open regression in the parser. {body} " * 2


def _cite(result: dict, text: str) -> dict:
    return next(c for c in result["citations"] if c["text"] == text)


def test_cut_issue_number_gets_the_full_link():
    ev = _evidence("https://github.com/colinhacks/zod/issues/19841")
    r = eval_draft(QUESTION, _draft("https://github.com/colinhacks/zod/issues/198"), ev)
    c = _cite(r, "https://github.com/colinhacks/zod/issues/198")
    assert not c["verified"]
    assert c["suggestion"] == "https://github.com/colinhacks/zod/issues/19841"
    full = "https://github.com/colinhacks/zod/issues/19841"
    assert any(full in x for x in r["revisions"])


def test_cut_owner_gets_the_shortest_matching_link():
    ev = _evidence(
        "https://github.com/oven-sh/bun/issues/123",
        "https://github.com/oven-sh/bun",
    )
    r = eval_draft(QUESTION, _draft("https://github.com/oven"), ev)
    assert _cite(r, "https://github.com/oven")["suggestion"] == "https://github.com/oven-sh/bun"


def test_git_suffix_is_dropped_from_the_suggestion():
    ev = json.dumps({"repository": "git+https://github.com/colinhacks/zod.git"})
    r = eval_draft(QUESTION, _draft("https://github.com/colin"), ev)
    assert _cite(r, "https://github.com/colin")["suggestion"] == "https://github.com/colinhacks/zod"


def test_no_suggestion_when_no_evidence_link_starts_with_it():
    ev = _evidence("https://github.com/colinhacks/zod/issues/19841")
    r = eval_draft(QUESTION, _draft("https://example.com/advisory/1"), ev)
    c = _cite(r, "https://example.com/advisory/1")
    assert not c["verified"]
    assert "suggestion" not in c
    assert not any("example.com" in x for x in r["revisions"])


def test_bare_host_gets_no_suggestion():
    ev = _evidence("https://github.com/colinhacks/zod/issues/19841")
    r = eval_draft(QUESTION, _draft("https://github.com"), ev)
    c = _cite(r, "https://github.com")
    assert "suggestion" not in c


def test_verified_links_carry_no_suggestion():
    ev = _evidence("https://github.com/colinhacks/zod/issues/19841")
    url = "https://github.com/colinhacks/zod/issues/19841"
    r = eval_draft(QUESTION, _draft(url), ev)
    c = _cite(r, "https://github.com/colinhacks/zod/issues/19841")
    assert c["verified"]
    assert "suggestion" not in c
