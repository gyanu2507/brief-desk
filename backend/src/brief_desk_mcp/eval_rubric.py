from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

# A backslash ends a URL: JSON evidence escapes newlines as a literal \n.
# So do CJK and fullwidth brackets, which some models wrap links in
# (GitHub URLs never contain them unescaped).
_URL_RE = re.compile(
    r"https?://[^\s)\]>'\"<>`\\"
    "\u3008-\u3011\u3014\u3015\uff08\uff09\uff3b\uff3d\uff5b\uff5d"
    "]+",
    re.I,
)
_ISSUE_RE = re.compile(r"(?<![A-Za-z0-9_])#(\d+)\b")
_PATH_RE = re.compile(
    r"\b([\w./-]+\.(?:ts|tsx|js|jsx|py|go|rs|md|json|yml|yaml|toml|css))\b",
    re.I,
)
_REPO_RE = re.compile(r"\b([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\b")
# Slashed words that cannot be owner/name repo citations.
_PATH_WORDS = {
    "actions", "blob", "commit", "commits", "compare", "discussions", "issue",
    "issues", "labels", "milestones", "pull", "pulls", "release", "releases",
    "tag", "tags", "tree", "wiki",
}
_PLAIN_WORD_RE = re.compile(r"[A-Z][a-z]+|[A-Z]{2,}s?")
_RULE_CODE_RE = re.compile(r"[A-Z]{1,4}\d+")
# An index is [2] or a range of items, [1-3].
_INDEX = r"(?:\[\d+(?:[-\u2013]\d+)?\])"
_FIELD_RE = re.compile(
    rf"([A-Za-z_]\w*{_INDEX}*(?:\.[A-Za-z_]\w*{_INDEX}*)*)\s*(?:[:=]\s*(.+))?"
)
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_ABSOLUTE_RE = re.compile(
    r"\b(always|never|guarantees?|100%|definitely|impossible|no risk)\b",
    re.I,
)


def _normalize_url(url: str) -> str:
    cleaned = url.rstrip(".,;:)")
    try:
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https"):
            return cleaned.lower()
        host = (parsed.netloc or "").lower()
        path = (parsed.path or "").rstrip("/")
        # Registries give repos as git URLs (github.com/o/r.git).
        path = path.removesuffix(".git")
        return f"{host}{path}"
    except Exception:
        return cleaned.lower()


def extract_citations(draft: str) -> list[dict[str, str]]:
    """Pull citation-like spans from a draft (order preserved, de-duped)."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []

    def add(kind: str, text: str, *, url: str | None = None) -> None:
        key = f"{kind}:{text.lower()}"
        if key in seen:
            return
        seen.add(key)
        row: dict[str, str] = {"kind": kind, "text": text}
        if url:
            row["url"] = url
        out.append(row)

    for m in _URL_RE.finditer(draft):
        raw = m.group(0).rstrip(".,;:)")
        add("url", raw, url=raw)

    for m in _ISSUE_RE.finditer(draft):
        add("issue", f"#{m.group(1)}")

    for m in _PATH_RE.finditer(draft):
        add("path", m.group(1))

    for m in _BACKTICK_RE.finditer(draft):
        inner = m.group(1).strip()
        if inner and len(inner) < 160:
            add("code", inner)

    # owner/name refs outside URLs only. Inside a URL, "tag/v2.7.0" or
    # "issues/12" would read as a repo.
    for m in _REPO_RE.finditer(_URL_RE.sub(" ", draft)):
        repo = m.group(1)
        if repo.lower().startswith(("http://", "https://")):
            continue
        owner, _, name = repo.partition("/")
        # Skip domain-like owners (example.com/...) and empty names.
        if not name or "." in owner or owner.lower() in {"http", "https"}:
            continue
        if _is_prose_pair(owner, name):
            continue
        add("repo", repo, url=f"https://github.com/{repo}")

    return out


def _is_prose_pair(owner: str, name: str) -> bool:
    """True for slashed words that are not repos: releases/1.2, 2026-12-16/17,
    PLR1733/PLR1736, Critical/High. Lowercase pairs like state/topology stay,
    since a made-up repo looks the same."""
    if owner.lower() in _PATH_WORDS or re.fullmatch(r"[\d.-]+", owner):
        return True
    if _RULE_CODE_RE.fullmatch(owner) and _RULE_CODE_RE.fullmatch(name):
        return True
    return bool(_PLAIN_WORD_RE.fullmatch(owner) and _PLAIN_WORD_RE.fullmatch(name))


def _evidence_haystack(evidence: str) -> str:
    return evidence.lower()


def _evidence_urls(evidence: str) -> set[str]:
    return {_normalize_url(m.group(0)) for m in _URL_RE.finditer(evidence)}


def suggest_url(cited: str, evidence: str) -> str | None:
    """The evidence link a cut-down citation most likely meant.

    Models shorten links (issues/198 for issues/19841, github.com/oven for
    github.com/oven-sh/bun). Any evidence URL that starts with the cited one
    is a candidate, and the shortest wins. A bare host is too vague to repair.
    """
    needle = _normalize_url(cited)
    if "/" not in needle:
        return None
    best: tuple[int, str] | None = None
    for m in _URL_RE.finditer(evidence):
        raw = m.group(0).rstrip(".,;:)").removesuffix(".git")
        norm = _normalize_url(raw)
        if norm == needle or not norm.startswith(needle):
            continue
        if best is None or len(norm) < best[0]:
            best = (len(norm), raw)
    return best[1] if best else None


def _url_in_evidence(needle: str, evidence: str) -> bool:
    """Exact match on a normalized URL from the pack.

    A cited URL also counts when it is a parent of a pack URL with at least
    owner/name depth (github.com/o/r for github.com/o/r/issues/1). Sharing a
    host or one path segment is not enough.
    """
    urls = _evidence_urls(evidence)
    if needle in urls:
        return True
    if needle.count("/") >= 2:
        return any(u.startswith(needle + "/") for u in urls)
    return False


def _issue_in_evidence(number: str, e: str) -> bool:
    """#N, a "number": N field, "issue N", or an issues/pull URL ending in N. Bare digits don't count."""
    n = re.escape(number)
    patterns = (
        rf"(?<![\w#])#{n}(?!\d)",
        rf"[\"']?number[\"']?\s*[:=]\s*{n}(?!\d)",
        rf"/(?:issues|pull|pulls)/{n}(?!\d)",
        rf"\b(?:issue|pr|pull request)\s+{n}(?!\d)",
    )
    return any(re.search(p, e) for p in patterns)


def _token_in_evidence(token: str, e: str) -> bool:
    """token appears with no word character glued to either end ("a/b" is not in "a/b-ui").

    A trailing ".git" is allowed, since registries give repos as git URLs.
    """
    return (
        re.search(
            rf"(?<![\w.-]){re.escape(token)}(?:\.git)?(?![\w-]|\.\w)", e
        )
        is not None
    )


Seg = tuple[str, list[tuple[int, int]]]


def _parse_field_path(path: str) -> list[Seg] | None:
    """Keys with their indexes, each index as an inclusive (first, last) range.
    None for a backwards range like [3-1]."""
    segs: list[Seg] = []
    for part in path.split("."):
        key, *idx = part.split("[")
        ranges = []
        for i in idx:
            first, _, last = i.rstrip("]").replace("\u2013", "-").partition("-")
            lo, hi = int(first), int(last or first)
            if hi < lo:
                return None
            ranges.append((lo, hi))
        segs.append((key, ranges))
    return segs


def _resolve(node: Any, segs: list[Seg]) -> tuple[bool, Any]:
    """Follow the path. A range must resolve the rest of the path on every
    item in it, and then has no single value (found is None)."""
    for n, (key, idx) in enumerate(segs):
        if not isinstance(node, dict) or key not in node:
            return False, None
        node = node[key]
        for k, (lo, hi) in enumerate(idx):
            if not isinstance(node, list) or hi >= len(node):
                return False, None
            if lo != hi:
                more_idx, rest = idx[k + 1 :], segs[n + 1 :]
                for item in node[lo : hi + 1]:
                    # Wrap the item so the indexes left on this key apply to it.
                    ok = (
                        _resolve({"": item}, [("", more_idx), *rest])[0]
                        if more_idx
                        else _resolve(item, rest)[0] if rest else True
                    )
                    if not ok:
                        return False, None
                return True, _RANGE
            node = node[lo]
    return True, node


_RANGE = object()


def _value_matches(found: Any, text: str) -> bool:
    if found is _RANGE:
        return False
    try:
        want = json.loads(text)
    except ValueError:
        want = text.strip("'\"")
    if isinstance(found, bool) or isinstance(want, bool):
        return found is want
    return found == want or str(found) == str(want)


def _field_ref_in_evidence(text: str, evidence: str) -> bool:
    """A reference to an evidence field, like `security.count: 0` or
    `releases.items[0]`. The path must exist, starting at any object in the
    evidence, and a value given must match the evidence. Evidence cut off at
    the size cap is not valid JSON: then each key must appear and the last
    key must carry the value."""
    m = _FIELD_RE.fullmatch(text.strip())
    if not m:
        return False
    path, value = m.group(1), m.group(2)
    if value is None and "." not in path and "[" not in path:
        return False
    segs = _parse_field_path(path)
    if segs is None:
        return False
    try:
        data = json.loads(evidence)
    except ValueError:
        data = None
    if data is not None:
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                ok, found = _resolve(node, segs)
                if ok and (value is None or _value_matches(found, value.strip())):
                    return True
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
        return False
    if not all(re.search(rf'"{re.escape(k)}"\s*:', evidence) for k, _ in segs):
        return False
    if value is None:
        return True
    v = value.strip()
    try:
        json.loads(v)
        val_re = re.escape(v) + r"(?=\s*[,\]}\n])"
    except ValueError:
        val_re = '"' + re.escape(v.strip("'\"")) + '"'
    return re.search(rf'"{re.escape(segs[-1][0])}"\s*:\s*{val_re}', evidence) is not None


def validate_citation(cite: dict[str, str], evidence: str) -> dict[str, Any]:
    """Mark a citation verified when its token appears in the evidence pack."""
    e = _evidence_haystack(evidence)
    kind = cite.get("kind", "")
    text = cite.get("text", "")
    if kind == "url":
        verified = _url_in_evidence(_normalize_url(text), evidence)
    elif kind == "issue":
        verified = _issue_in_evidence(text.lstrip("#"), e)
    elif kind == "repo":
        verified = _token_in_evidence(text.lower(), e)
    elif kind == "path":
        verified = text.lower() in e
    elif kind == "code":
        if re.fullmatch(r"#\d+", text.strip()):
            # A backticked issue ref is checked like any other issue ref.
            verified = _issue_in_evidence(text.strip().lstrip("#"), e)
        else:
            # JSON evidence escapes quotes and newlines inside strings.
            unescaped = e.replace('\\"', '"').replace("\\n", "\n")
            verified = (
                text.lower() in e
                or text.lower() in unescaped
                or _field_ref_in_evidence(text, evidence)
            )
    else:
        verified = False

    row: dict[str, Any] = {**cite, "verified": verified}
    if verified:
        row["matched"] = text
    return row


def extract_evidence_links(evidence: str, limit: int = 12) -> list[dict[str, str]]:
    """Collect http(s) links and owner/repo refs from the evidence pack."""
    links: list[dict[str, str]] = []
    seen: set[str] = set()

    for m in _URL_RE.finditer(evidence):
        url = m.group(0).rstrip(".,;:)")
        key = url.lower()
        if key in seen:
            continue
        seen.add(key)
        links.append({"label": url, "url": url})
        if len(links) >= limit:
            return links

    for m in _REPO_RE.finditer(evidence):
        repo = m.group(1)
        owner, _, name = repo.partition("/")
        if not name or "." in owner:
            continue
        url = f"https://github.com/{repo}"
        key = url.lower()
        if key in seen:
            continue
        seen.add(key)
        links.append({"label": repo, "url": url})
        if len(links) >= limit:
            break
    return links


def eval_draft(question: str, draft: str, evidence: str) -> dict[str, Any]:
    q = question.lower()
    d = draft.strip()
    e = evidence.lower()
    words = [w for w in re.sub(r"[^\w\s./+-]", " ", q).split() if len(w) > 3][:12]
    hit = sum(1 for w in words if w in d.lower())
    coverage = hit / len(words) if words else 0.5

    citations_raw = extract_citations(d)
    citations = [validate_citation(c, evidence) for c in citations_raw]
    for c in citations:
        if c.get("kind") == "url" and not c.get("verified"):
            hint = suggest_url(c["text"], evidence)
            if hint:
                c["suggestion"] = hint
    verified_n = sum(1 for c in citations if c.get("verified"))
    has_cite = len(citations) > 0
    unverified = [c for c in citations if not c.get("verified")]
    absolute = bool(_ABSOLUTE_RE.search(d))
    invent_risk = bool(absolute and verified_n == 0 and len(evidence) < 200)
    absolute_with_gaps = bool(absolute and unverified)
    grounded = len(evidence) > 40 and (verified_n > 0 or (has_cite and coverage >= 0.35))
    completeness = min(1.0, len(d) / 280) * 0.5 + coverage * 0.5
    if verified_n > 0 and not unverified:
        citation = min(1.0, 0.55 + 0.15 * verified_n)
    elif verified_n > 0:
        citation = 0.5
    elif has_cite:
        citation = 0.35
    elif "readme" in e or "path" in e:
        citation = 0.4
    else:
        citation = 0.15
    groundedness = 0.25 if invent_risk else (0.85 if grounded else 0.45)
    if absolute_with_gaps:
        groundedness = min(groundedness, 0.4)
    overall = round((groundedness * 0.45 + completeness * 0.35 + citation * 0.2) * 100, 1)
    passed = (
        overall >= 55
        and not invent_risk
        and not absolute_with_gaps
        and (verified_n > 0 or not has_cite or coverage >= 0.4)
        and len(unverified) == 0
    )

    revisions: list[str] = []
    warnings: list[str] = []
    if not has_cite:
        revisions.append("Add citations: file paths, #issue/#PR, or source URLs from the evidence.")
    if unverified:
        sample = ", ".join(c["text"] for c in unverified[:4])
        warnings.append(f"Unverified citations (not found in evidence): {sample}")
        revisions.append("Replace unverified citations with tokens that appear in the evidence pack.")
        for c in unverified:
            if c.get("suggestion"):
                revisions.append(
                    f"Replace {c['text']} with {c['suggestion']}, "
                    "the matching link in the evidence."
                )
    if coverage < 0.35:
        revisions.append("Address more of the user question terms explicitly.")
    if len(d) < 120:
        revisions.append("Expand the answer with concrete evidence details.")
    if invent_risk or absolute_with_gaps:
        warnings.append("Absolute claims without fully verified citations.")
        revisions.append("Remove absolute claims that are not backed by the pack.")
    for m in _ABSOLUTE_RE.finditer(d):
        span = d[max(0, m.start() - 40) : m.end() + 40].strip()
        if verified_n == 0 or unverified:
            warnings.append(f"Strong wording near: “{span[:90]}”")
            break
    if passed and not revisions:
        revisions.append("Ship as-is.")

    # De-dupe warnings while preserving order.
    seen_w: set[str] = set()
    uniq_warnings: list[str] = []
    for w in warnings:
        if w not in seen_w:
            seen_w.add(w)
            uniq_warnings.append(w)

    return {
        "scores": {
            "groundedness": round(groundedness, 2),
            "completeness": round(completeness, 2),
            "citation": round(citation, 2),
            "overall": overall,
        },
        "pass": passed,
        "revisions": revisions,
        "citations": citations,
        "warnings": uniq_warnings,
        "evidence_links": extract_evidence_links(evidence),
        "note": (
            "Heuristic rubric with citation checks against the evidence pack "
            "(no paid eval API). Treat unverified citations as warnings."
        ),
    }
