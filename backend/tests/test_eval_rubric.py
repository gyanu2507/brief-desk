from brief_desk_mcp.eval_rubric import eval_draft, extract_citations, validate_citation


def test_extract_citations_urls_issues_paths():
    draft = (
        "See https://github.com/facebook/react and #123 plus `src/index.ts` "
        "and packages/react/README.md."
    )
    cites = extract_citations(draft)
    kinds = {c["kind"] for c in cites}
    assert "url" in kinds
    assert "issue" in kinds
    assert "path" in kinds or "code" in kinds


def test_validate_citation_against_evidence():
    evidence = '{"repo":"facebook/react","issues":[{"number":123}],"readme":"src/index.ts"}'
    ok = validate_citation({"kind": "issue", "text": "#123"}, evidence)
    assert ok["verified"] is True
    bad = validate_citation({"kind": "issue", "text": "#999"}, evidence)
    assert bad["verified"] is False


def test_eval_draft_flags_unverified_and_exposes_links():
    evidence = (
        '{"repo":"facebook/react","url":"https://github.com/facebook/react",'
        '"readme":"Concurrent features live in packages/react"}'
    )
    draft = (
        "Plan: github · risks · facebook/react\n\n"
        "facebook/react README covers Concurrent features in packages/react. "
        "Unrelated claim cites https://example.com/not-in-evidence."
    )
    result = eval_draft("Brief facebook/react risks", draft, evidence)
    assert "citations" in result
    assert "warnings" in result
    assert "evidence_links" in result
    assert any(not c["verified"] for c in result["citations"])
    assert any("Unverified" in w for w in result["warnings"])
    assert any("facebook/react" in link["label"] or "github.com" in link["url"] for link in result["evidence_links"])


def test_eval_draft_verified_path_passes():
    evidence = "path: src/server.ts\nrepo: vercel/next.js\nhttps://github.com/vercel/next.js"
    draft = (
        "Plan: github · overview · vercel/next.js\n\n"
        "The overview in src/server.ts matches vercel/next.js docs at "
        "https://github.com/vercel/next.js."
    )
    result = eval_draft("Summarize vercel/next.js server entry", draft, evidence)
    assert result["pass"] is True
    assert any(c["verified"] for c in result["citations"])
    assert result["scores"]["citation"] >= 0.55


def test_issue_needs_an_issue_reference_not_bare_digits():
    evidence = '{"stars": 2026, "pushed_at": "2026-11-02", "items": [{"number": 41}]}'
    assert validate_citation({"kind": "issue", "text": "#2026"}, evidence)["verified"] is False
    assert validate_citation({"kind": "issue", "text": "#41"}, evidence)["verified"] is True
    assert validate_citation({"kind": "issue", "text": "#4"}, evidence)["verified"] is False
    assert validate_citation({"kind": "issue", "text": "#7"}, "see issue 7 and PR #8")["verified"] is True
    url_only = "https://github.com/o/r/pull/88"
    assert validate_citation({"kind": "issue", "text": "#88"}, url_only)["verified"] is True


def test_url_needs_a_matching_pack_url():
    evidence = '{"url": "https://github.com/o/r", "issue": "https://github.com/o/r/issues/12"}'
    ok = ("https://github.com/o/r/issues/12", "http://github.com/o/r/", "https://github.com/o/r")
    for url in ok:
        assert validate_citation({"kind": "url", "text": url}, evidence)["verified"] is True, url
    bad = (
        "https://github.com/o/r/issues/13",
        "https://github.com/o/r/releases/tag/v9.0.0",
        "https://docs.example.com/o/r",
        "https://github.com/o",
    )
    for url in bad:
        assert validate_citation({"kind": "url", "text": url}, evidence)["verified"] is False, url


def test_repo_needs_the_whole_owner_name_token():
    evidence = "repo: acme/widget\nhttps://github.com/acme/widget-ui\nvercel/next.js."
    assert validate_citation({"kind": "repo", "text": "acme/widget"}, evidence)["verified"] is True
    assert validate_citation({"kind": "repo", "text": "vercel/next.js"}, evidence)["verified"] is True
    assert validate_citation({"kind": "repo", "text": "acme/gadget"}, "acme gadget acme/widget")["verified"] is False
    assert validate_citation({"kind": "repo", "text": "acme/widget"}, "acme/widget-ui")["verified"] is False


def test_repo_refs_are_not_read_out_of_urls():
    cites = extract_citations("Release https://github.com/o/r/releases/tag/v2.7.0 fixed it.")
    assert [c["kind"] for c in cites] == ["url"]


# npm and PyPI give the repo as a git URL, e.g. "git+https://github.com/colinhacks/zod.git".
GIT_URL_EVIDENCE = '{"repository":{"type":"git","url":"git+https://github.com/colinhacks/zod.git"}}'


def test_repo_url_matches_git_url_in_evidence():
    row = validate_citation(
        {"kind": "url", "text": "https://github.com/colinhacks/zod"}, GIT_URL_EVIDENCE
    )
    assert row["verified"] is True


def test_git_url_citation_matches_plain_repo_url():
    evidence = '{"url":"https://github.com/colinhacks/zod"}'
    row = validate_citation(
        {"kind": "url", "text": "https://github.com/colinhacks/zod.git"}, evidence
    )
    assert row["verified"] is True


def test_repo_token_matches_git_url_in_evidence():
    row = validate_citation({"kind": "repo", "text": "colinhacks/zod"}, GIT_URL_EVIDENCE)
    assert row["verified"] is True


def test_git_suffix_does_not_widen_matches():
    other = validate_citation(
        {"kind": "repo", "text": "colinhacks/zo"}, GIT_URL_EVIDENCE
    )
    assert other["verified"] is False
    file_like = validate_citation(
        {"kind": "repo", "text": "colinhacks/zod"}, '{"path":"colinhacks/zod.gitignore"}'
    )
    assert file_like["verified"] is False
    wrong_owner = validate_citation(
        {"kind": "url", "text": "https://github.com/someone/zod"}, GIT_URL_EVIDENCE
    )
    assert wrong_owner["verified"] is False


def test_url_in_backticks_stops_at_the_backtick():
    draft = "Repository: `git+https://github.com/colinhacks/zod.git`"
    urls = [c for c in extract_citations(draft) if c["kind"] == "url"]
    assert [u["text"] for u in urls] == ["https://github.com/colinhacks/zod.git"]
    assert validate_citation(urls[0], GIT_URL_EVIDENCE)["verified"] is True
