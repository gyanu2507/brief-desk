"""False alarms from the 30-repo hand check (docs/citation-measurement).

Each case here was marked unverified on a real draft although nothing was
made up. The fakes next to them must stay caught.
"""

import json

import pytest

from brief_desk_mcp.eval_rubric import extract_citations, validate_citation

EVIDENCE = json.dumps(
    {
        "mode": "risks",
        "gather": {
            "ask": {
                "repo": "acme/widget",
                "open_issues": 150,
                "issues_and_prs": {"items": [{"number": 12, "title": "Crash"}]},
            },
            "releases": {"items": []},
            "security": {"count": 0, "items": []},
        },
    },
    indent=2,
)

# Cut mid-string, the way an 8,000-character evidence cap leaves it.
TRUNCATED = (
    '{\n  "gather": {\n    "ask": {\n      "open_issues": 150\n    },\n'
    '    "security": {\n      "count": 0\n    },\n    "readme": "Widget is a'
)


def repo_tokens(draft: str) -> list[str]:
    return [c["text"] for c in extract_citations(draft) if c["kind"] == "repo"]


def verified(kind: str, text: str, evidence: str = EVIDENCE) -> bool:
    return validate_citation({"kind": kind, "text": text}, evidence)["verified"]


@pytest.mark.parametrize(
    "prose",
    [
        "releases/0.168.1",
        "issues/items",
        "2026-12-16/17",
        "PLR1733/PLR1736",
        "Agent/Tool",
        "Issues/PRs",
        "Critical/High",
    ],
)
def test_slashed_prose_is_not_a_repo_citation(prose):
    assert repo_tokens(f"The {prose} split matters here.") == []


@pytest.mark.parametrize(
    "repo",
    [
        "facebook/react",
        "Microsoft/TypeScript",
        "PowerShell/PowerShell",
        "quillstack/collaboration",
    ],
)
def test_repo_names_are_still_citations(repo):
    assert repo_tokens(f"A companion project, {repo}, ships the rest.") == [repo]


@pytest.mark.parametrize(
    "ref",
    [
        "security.count: 0",
        "gather.security.count: 0",
        "releases.items: []",
        "ask.open_issues: 150",
        "open_issues: 150",
        "gather.ask.issues_and_prs.items[0]",
        "issues_and_prs.items[0].number: 12",
    ],
)
def test_field_reference_matching_the_evidence_is_verified(ref):
    assert verified("code", ref)


@pytest.mark.parametrize(
    "ref",
    [
        "security.count: 3",
        "open_issues: 9999",
        "security.severity: high",
        "releases.items[0]",
        "gather.fake_field: 1",
        "ask.issues_and_prs.items[0].number: 99",
    ],
)
def test_field_reference_that_disagrees_is_not_verified(ref):
    assert not verified("code", ref)


def test_field_reference_checks_cut_off_evidence():
    assert verified("code", "security.count: 0", TRUNCATED)
    assert verified("code", "open_issues: 150", TRUNCATED)
    assert not verified("code", "security.count: 2", TRUNCATED)
    assert not verified("code", "security.severity: high", TRUNCATED)


def test_url_followed_by_escaped_newline_in_evidence_is_verified():
    url = "https://github.com/nodejs/node/pull/68181"
    evidence = json.dumps({"notes": f"workers [#68181]({url}\n\nmore"})
    assert "\\n" in evidence
    assert verified("url", url, evidence)


def test_backticked_issue_number_is_checked_as_an_issue():
    evidence = json.dumps({"items": [{"number": 2692, "title": "Fix"}]}, indent=2)
    assert verified("code", "#2692", evidence)
    assert not verified("code", "#9999", evidence)


def test_code_span_matches_through_json_escaped_quotes():
    evidence = json.dumps({"body": 'Unquoting `x: "int # comment" | None = 1` moved the default'})
    assert '\\"int' in evidence
    assert verified("code", 'x: "int # comment" | None = 1', evidence)
    assert not verified("code", 'x: "str # comment" | None = 1', evidence)
