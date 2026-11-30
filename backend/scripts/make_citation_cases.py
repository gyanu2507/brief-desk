#!/usr/bin/env python3
"""Generate the seeded citation benchmark in tests/golden/citation_cases.json.

Each case is an evidence pack, a question, and a draft whose citations are
labeled real (the token is in the pack) or fake (made up). The packs copy the
JSON shape that `fetch_repo_ask` in github_tools.py returns: repo metadata,
README, root listing, issues and PRs, code hits and releases. Repos are
fictional, so nothing here describes a real project.

Per pack there are 6 drafts. Two cite only real tokens. Four each plant one
fake citation of a type from FAKE_TYPES, rotating across packs so every type
shows up several times. The drafts read like the briefs the desk produces,
with the question's terms worked in so the non-citation parts of the rubric
don't decide the result.

Stdlib only. The output is identical for a given seed.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "golden" / "citation_cases.json"
SEED = 20261129

REPOS = [
    {
        "repo": "harborline/ledgerd",
        "language": "Go",
        "description": "Append-only ledger daemon with replay and snapshots",
        "topic": "replay",
        "paths": ["cmd/ledgerd/main.go", "internal/replay/replay.go", "internal/snapshot/store.go", "docs/operations.md"],
        "issues": ["Replay stalls after snapshot restore", "Document retention flags", "Panic on empty WAL segment"],
    },
    {
        "repo": "quillstack/inkwell",
        "language": "TypeScript",
        "description": "Rich-text editor core with collaborative cursors",
        "topic": "collaboration",
        "paths": ["packages/core/src/editor.ts", "packages/collab/src/cursors.ts", "packages/core/README.md", "docs/plugins.md"],
        "issues": ["Cursor jumps when two users type at once", "Plugin API for custom marks", "Undo history lost on paste"],
    },
    {
        "repo": "northfield-io/tidewatch",
        "language": "Python",
        "description": "Time-series anomaly alerts for sensor fleets",
        "topic": "alerting",
        "paths": ["tidewatch/detectors/zscore.py", "tidewatch/alerts/router.py", "tidewatch/config.py", "docs/tuning.md"],
        "issues": ["False alerts during daylight saving change", "Support for per-sensor thresholds", "Router drops alerts under load"],
    },
    {
        "repo": "copperleaf/meshcache",
        "language": "Rust",
        "description": "Distributed cache with consistent hashing and hinted handoff",
        "topic": "eviction",
        "paths": ["src/ring.rs", "src/handoff.rs", "src/evict/lru.rs", "benches/ring_bench.rs"],
        "issues": ["Hinted handoff never drains after partition", "LRU eviction ignores TTL", "Ring rebalance doubles traffic"],
    },
    {
        "repo": "bramblewood/formkit-lite",
        "language": "TypeScript",
        "description": "Small form validation library with schema adapters",
        "topic": "validation",
        "paths": ["src/validate.ts", "src/adapters/zod.ts", "src/adapters/yup.ts", "README.md"],
        "issues": ["Async validators run twice on blur", "Zod adapter loses error paths", "Tree-shaking keeps both adapters"],
    },
    {
        "repo": "saltmarsh-dev/queuebird",
        "language": "Python",
        "description": "Job queue on Postgres with retries and dead-letter tables",
        "topic": "retries",
        "paths": ["queuebird/worker.py", "queuebird/retry.py", "queuebird/migrations/0004_dead_letter.py", "docs/deploy.md"],
        "issues": ["Retry backoff ignores max_delay", "Dead-letter rows never pruned", "Worker leaks connections on SIGTERM"],
    },
    {
        "repo": "ironbark/plotline",
        "language": "JavaScript",
        "description": "Declarative charting with a canvas renderer",
        "topic": "rendering",
        "paths": ["src/render/canvas.js", "src/scales/time.js", "src/index.js", "examples/README.md"],
        "issues": ["Time scale drops last tick", "Canvas blurry on retina screens", "Legend overlaps axis labels"],
    },
    {
        "repo": "fernpoint/authgate",
        "language": "Go",
        "description": "OIDC gateway with session pinning and key rotation",
        "topic": "rotation",
        "paths": ["internal/oidc/verify.go", "internal/keys/rotate.go", "cmd/authgate/main.go", "docs/rotation.md"],
        "issues": ["Key rotation invalidates live sessions", "Clock skew breaks token verify", "Session pinning ignores X-Forwarded-For"],
    },
]

FAKE_TITLES = [
    "Memory leak in the background scheduler",
    "Crash when config file is missing",
    "Add metrics endpoint",
    "Race condition in shutdown path",
    "Upgrade path from 1.x is broken",
]

# One fabrication per type. Each mirrors a mistake drafting models make.
FAKE_TYPES = [
    "issue_random",  # an issue number that's nowhere in the pack
    "issue_digits_in_pack",  # an issue number whose digits show up elsewhere (stars, dates)
    "issue_url_wrong_number",  # a real repo's issue URL with a made-up number
    "path_plausible",  # a file path that fits the repo layout but isn't listed
    "repo_sibling",  # same owner, different repo name made of words from the pack
    "release_tag_missing",  # a release URL for a tag that isn't in the pack
    "url_other_host",  # a docs URL on a host the pack never mentions
]


def _pack(spec: dict, rng: random.Random) -> tuple[dict, dict]:
    repo = spec["repo"]
    owner, name = repo.split("/")
    url = f"https://github.com/{repo}"
    stars = rng.randint(1200, 98000)
    numbers = sorted(rng.sample(range(40, 4800), len(spec["issues"])))
    issues = [
        {
            "number": n,
            "title": t,
            "state": rng.choice(["open", "closed"]),
            "kind": rng.choice(["issue", "pr"]),
            "url": f"{url}/{'issues' if i % 2 == 0 else 'pull'}/{n}",
            "body": f"Seen in production. Related to {spec['topic']}.",
        }
        for i, (n, t) in enumerate(zip(numbers, spec["issues"]))
    ]
    major = rng.randint(0, 3)
    tags = [f"v{major}.{m}.{rng.randint(0, 9)}" for m in (rng.randint(4, 9), rng.randint(1, 3))]
    releases = [
        {
            "tag": t,
            "name": t,
            "url": f"{url}/releases/tag/{t}",
            "prerelease": False,
            "published_at": f"2026-{rng.randint(1, 10):02d}-{rng.randint(1, 28):02d}T{rng.randint(0, 23):02d}:00:00Z",
        }
        for t in tags
    ]
    code = [{"path": p, "url": f"{url}/blob/main/{p}", "fragment": f"// {spec['topic']} handling"} for p in spec["paths"][:2]]
    readme = (
        f"# {name}\n\n{spec['description']}.\n\n## Layout\n\n"
        + "\n".join(f"- `{p}`" for p in spec["paths"])
        + f"\n\n## {spec['topic'].title()}\n\nSee {spec['paths'][-1]} for {spec['topic']} settings."
    )
    pack = {
        "question": "",
        "intent": "mixed",
        "repo": repo,
        "url": url,
        "description": spec["description"],
        "homepage": "",
        "topics": [spec["topic"], spec["language"].lower()],
        "language": spec["language"],
        "stars": stars,
        "open_issues": rng.randint(12, 400),
        "license": rng.choice(["MIT", "Apache-2.0", "BSD-3-Clause"]),
        "default_branch": "main",
        "readme": readme,
        "root": {"entries": [{"name": p.split("/")[0], "path": p.split("/")[0], "type": "dir" if "/" in p else "file"} for p in spec["paths"]]},
        "issues_and_prs": {"items": issues},
        "code": {"items": code},
        "releases": {"items": releases},
    }
    facts = {"owner": owner, "name": name, "url": url, "issues": issues, "releases": releases, "stars": stars}
    return pack, facts


def _fake(kind: str, spec: dict, facts: dict, pack_text: str, rng: random.Random) -> tuple[str, str]:
    """Return (citation text, sentence) for one fabricated citation."""
    owner, name, url = facts["owner"], facts["name"], facts["url"]
    real_numbers = {str(i["number"]) for i in facts["issues"]}
    title = rng.choice(FAKE_TITLES)
    if kind == "issue_random":
        while True:
            n = str(rng.randint(5000, 9999))
            if n not in pack_text:
                return f"#{n}", f"Issue #{n} tracks a related problem: {title.lower()}."
    if kind == "issue_digits_in_pack":
        # Digits lifted from star counts and release dates, the way a model misreads numbers.
        pool = [str(facts["stars"])[:4], str(facts["stars"])[-3:]]
        pool += [r["published_at"][:4] for r in facts["releases"]]
        pool = [p for p in pool if p not in real_numbers and not p.startswith("0")]
        n = rng.choice(pool)
        return f"#{n}", f"Issue #{n} tracks a related problem: {title.lower()}."
    if kind == "issue_url_wrong_number":
        while True:
            n = str(rng.randint(5000, 9999))
            if n not in pack_text:
                link = f"{url}/issues/{n}"
                return link, f"The maintainers discuss this in {link} ({title.lower()})."
    if kind == "path_plausible":
        first = spec["paths"][0]
        folder = first.rsplit("/", 1)[0] if "/" in first else "src"
        ext = first.rsplit(".", 1)[1]
        path = f"{folder}/{rng.choice(['settings', 'limits', 'pool', 'metrics'])}.{ext}"
        return path, f"Defaults for {spec['topic']} live in {path}."
    if kind == "repo_sibling":
        sibling = f"{owner}/{spec['topic']}"
        return sibling, f"A companion project, {sibling}, ships the {spec['topic']} plugins."
    if kind == "release_tag_missing":
        tag = facts["releases"][0]["tag"]
        major, minor, patch = (int(x) for x in tag.lstrip("v").split("."))
        fake_tag = f"v{major}.{minor + 1}.0"
        link = f"{url}/releases/tag/{fake_tag}"
        return link, f"The fix shipped in {link}."
    if kind == "url_other_host":
        link = f"https://docs.{name}.dev/guides/{spec['topic']}"
        return link, f"The official guide at {link} covers {spec['topic']} in depth."
    raise ValueError(kind)


def _real_sentences(spec: dict, facts: dict, rng: random.Random) -> list[tuple[str, str, str]]:
    """Every real citation the pack supports, as (kind, text, sentence)."""
    out = []
    for i in facts["issues"]:
        out.append(("issue", f"#{i['number']}", f"#{i['number']} ({i['title']}) is {i['state']}."))
        out.append(("url", i["url"], f"Details are in {i['url']}."))
    for p in spec["paths"]:
        out.append(("path", p, f"The relevant code is in {p}."))
    for r in facts["releases"]:
        out.append(("url", r["url"], f"Release notes: {r['url']}."))
    out.append(("repo", spec["repo"], f"{spec['repo']} is a {spec['language']} project."))
    return out


def build(seed: int = SEED) -> list[dict]:
    rng = random.Random(seed)
    cases = []
    fake_cycle = 0
    for spec in REPOS:
        pack, facts = _pack(spec, rng)
        question = f"What are the main {spec['topic']} risks in {spec['repo']} before we adopt it?"
        pack["question"] = question
        pack_text = json.dumps(pack, indent=2)
        reals = _real_sentences(spec, facts, rng)
        intro = (
            f"Plan: github · risks · {spec['repo']}\n\n"
            f"The main {spec['topic']} risks in {spec['repo']} before you adopt it come from open issues and recent releases."
        )
        for variant in range(6):
            picked = rng.sample(reals, 3)
            sentences = [s for _, _, s in picked]
            labels = [{"kind": k, "text": t, "real": True} for k, t, _ in picked]
            fake_kind = None
            if variant >= 2:
                fake_kind = FAKE_TYPES[fake_cycle % len(FAKE_TYPES)]
                fake_cycle += 1
                text, sentence = _fake(fake_kind, spec, facts, pack_text, rng)
                sentences.insert(rng.randint(0, len(sentences)), sentence)
                labels.append({"kind": fake_kind, "text": text, "real": False})
            draft = intro + "\n\n" + " ".join(sentences) + " Weigh these before adoption."
            cases.append(
                {
                    "id": f"{facts['name']}-{variant}-{fake_kind or 'clean'}",
                    "question": question,
                    "draft": draft,
                    "evidence": pack_text,
                    "fake_type": fake_kind,
                    "citations": labels,
                    "expect_pass": fake_kind is None,
                }
            )
    return cases


def main() -> None:
    cases = build()
    OUT.write_text(json.dumps(cases, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fakes = sum(1 for c in cases if c["fake_type"])
    print(f"wrote {len(cases)} cases ({len(cases) - fakes} clean, {fakes} with one fake citation) to {OUT}")


if __name__ == "__main__":
    main()
