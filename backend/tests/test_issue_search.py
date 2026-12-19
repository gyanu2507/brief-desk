"""Issue search must send a query GitHub accepts and still find something."""

from urllib.parse import parse_qs, urlparse

import brief_desk_mcp.github_tools as gt

QUESTION = "What are the biggest risks and open issues right now?"
REJECTED = "Query must include 'is:issue' or 'is:pull-request'"

ISSUE = {
    "number": 7,
    "title": "Parser crashes on empty input",
    "state": "open",
    "html_url": "https://github.com/acme/widget/issues/7",
    "body": "Steps to reproduce",
}
PR = {
    **ISSUE,
    "number": 8,
    "html_url": "https://github.com/acme/widget/pull/8",
    "pull_request": {"url": "https://api.github.com/repos/acme/widget/pulls/8"},
}


def fake_github(sent: list[str], accepts_or: bool = True):
    """Behave like GitHub today: reject unscoped queries, AND every word."""

    async def github_json(path: str, accept: str | None = None):
        q = parse_qs(urlparse(path).query)["q"][0]
        sent.append(q)
        words = q.split()
        if not any(
            w.strip("()") in ("is:issue", "is:pr", "is:pull-request") for w in words
        ):
            return False, None, 422, REJECTED
        if "OR" in words and not accepts_or:
            return False, None, 422, REJECTED
        if "OR" in words and "advanced_search=true" not in path:
            return True, {"items": []}, 200, None  # legacy search reads OR as a word
        free_words = [w for w in words if ":" not in w and w not in ("OR",)]
        if free_words:
            return True, {"items": []}, 200, None
        items = [ISSUE] if "is:issue" in q and "is:pr" not in q else [ISSUE, PR]
        return True, {"items": items}, 200, None

    return github_json


async def test_every_query_is_scoped_to_issues_or_prs(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(gt, "github_json", fake_github(sent))
    await gt.fetch_issue_hits("acme/widget", QUESTION)
    assert sent
    for q in sent:
        assert "is:issue" in q or "is:pr" in q, q


async def test_falls_back_to_open_items_when_terms_match_nothing(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(gt, "github_json", fake_github(sent))
    hits = await gt.fetch_issue_hits("acme/widget", QUESTION)
    assert "error" not in hits
    assert [i["kind"] for i in hits["items"]] == ["issue", "pr"]
    assert "is:open" in sent[-1]


async def test_retries_issues_only_when_or_is_rejected(monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(gt, "github_json", fake_github(sent, accepts_or=False))
    hits = await gt.fetch_issue_hits("acme/widget", QUESTION)
    assert "error" not in hits
    assert [i["number"] for i in hits["items"]] == [7]


async def test_reports_error_when_github_fails(monkeypatch):
    async def down(path: str, accept: str | None = None):
        return False, None, 503, "unavailable"

    monkeypatch.setattr(gt, "github_json", down)
    hits = await gt.fetch_issue_hits("acme/widget", QUESTION)
    assert hits["items"] == []
    assert hits["error"].startswith("503")
