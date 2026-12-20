"""Two checker misses found while comparing fallback models on 2026-12-20.

gpt-oss models wrap links in fullwidth brackets, and the closing bracket was
read as part of the URL. A field reference over a range of list items, like
`releases.items[1-3]`, could not be parsed at all.
"""

import json

import pytest

from brief_desk_mcp.eval_rubric import eval_draft, extract_citations, validate_citation

URL = "https://github.com/oven-sh/bun/pull/35356"
EVIDENCE = json.dumps(
    {
        "gather": {
            "ask": {"repo": "oven-sh/bun", "issues_and_prs": {"items": [{"url": URL}]}},
            "releases": {
                "items": [{"tag": "v1"}, {"tag": "v2"}, {"tag": "v3"}, {"tag": "v4"}]
            },
        }
    },
    indent=2,
)


def _check(text: str, kind: str = "code") -> bool:
    return validate_citation({"kind": kind, "text": text}, EVIDENCE)["verified"]


@pytest.mark.parametrize(
    "draft",
    [
        f"See 【{URL}】 for the fix.",
        f"See 「{URL}」.",
        f"See （{URL}） here.",
        f"See ［{URL}］.",
    ],
)
def test_fullwidth_brackets_end_a_url(draft):
    urls = [c["text"] for c in extract_citations(draft) if c["kind"] == "url"]
    assert urls == [URL]
    assert eval_draft("q", draft, EVIDENCE)["citations"][0]["verified"] is True


def test_a_made_up_url_in_brackets_is_still_caught():
    draft = "See 【https://github.com/oven-sh/bun/pull/99999】."
    cites = eval_draft("q", draft, EVIDENCE)["citations"]
    assert [c["verified"] for c in cites if c["kind"] == "url"] == [False]


@pytest.mark.parametrize(
    "text",
    ["releases.items[1-3]", "gather.releases.items[0-3]", "releases.items[1\u20133]"],
)
def test_a_range_of_existing_items_is_verified(text):
    assert _check(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "releases.items[2-4]",  # item 4 does not exist
        "releases.items[3-1]",  # backwards
        "releases.missing[0-1]",
        "releases.items[1-2]: v2",  # one value cannot match a range
    ],
)
def test_a_range_past_the_evidence_is_not(text):
    assert _check(text) is False


def test_a_range_then_a_key_needs_the_key_on_every_item():
    assert _check("releases.items[0-3].tag") is True
    assert _check("releases.items[0-3].name") is False
