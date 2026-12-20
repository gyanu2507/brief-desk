# brief-desk

[![XERJ Corpus Hub contributor](https://hub.xerj.org/contributors/gyanu2507/badge.svg)](https://hub.xerj.org/contributors/gyanu2507)

One-repo engineering briefing desk: Next.js + CopilotKit (AG-UI) + **Python MCP**.

Pick a source (auto, GitHub, docs URL, compare, corpus), run the agent, get a cited brief. Free-form chat can call the same MCP tools. Tool cards, a live plan board, and cancel are built into the UI.

```
Browser
    │
    ├─ Run agent / demos  →  POST /api/brief-run  →  MCP + Groq draft
    └─ Free-form chat     →  CopilotKit → MCP tools
                │
                ▼
         Python MCP (backend/)
           ├── brief_auto / brief_orchestrate
           ├── brief_eval
           ├── brief_fetch_url / brief_web_search
           ├── brief_github_trending / brief_github_search
           ├── brief_repo_* (ask/overview/file/releases/security)
           └── brief_corpus  →  mcp/corpus/*.md
```

## Features

- **Deterministic run path** (`/api/brief-run`): gather → draft → eval → revise
- **Fallback model**: when the main model is out of Groq's daily quota, drafts move to `openai/gpt-oss-20b`, which has its own quota. The run status names the model that wrote the brief and says when it was the fallback. Set `BRIEF_RUN_FALLBACK_MODEL` to change it, or to `none` to turn it off.
- **Autonomous auto mode** (`brief_auto`): invents plan from a free-form goal
- **Web search** (`brief_web_search`): DuckDuckGo Instant Answer, no API key
- **GitHub trending** (`brief_github_trending`): live scrape of github.com/trending
- **Repo search** (`brief_github_search`): GitHub Search API shortlists
- **Releases + security** (`brief_repo_releases`, `brief_repo_security`)
- **In-chat tool cards** for MCP calls on the free-form path
- **Live plan board** (SSE step events) + **Cancel run**
- **Brief history** (reopen / copy / download `.md`)
- **Optional GitHub sign-in** (Supabase): syncs history + saved shortcuts across devices; guest mode stays localStorage
- **Light / dark / system** theme
- Bundled sample corpus under `mcp/corpus/` (no separate packages)

## Setup

```bash
cd brief-desk
cp .env.example .env.local
# OPENAI_API_KEY = Groq key (https://console.groq.com)
npm install
# Python MCP (uv installs deps from backend/pyproject.toml)
cd backend && uv sync --extra dev && cd ..
```

Requires [uv](https://github.com/astral-sh/uv) and Python 3.11+. See [CONTRIBUTING.md](./CONTRIBUTING.md).

## Run

```bash
npm run dev
```

- UI: http://localhost:3000
- Python MCP health: http://127.0.0.1:3108/health (`runtime: python`, `version: 0.10.0`)

### Docker Compose

```bash
cp .env.example .env.local   # set OPENAI_API_KEY
docker compose up --build
```

Same ports: UI `:3000`, MCP `:3108`.

### Sources

| Source | What you set | Behavior |
|---|---|---|
| **Auto** | free-form goal with `owner/name`, URL, npm/PyPI package, trending, or “find libs…” | `brief_auto` then draft/eval |
| **Trending** | language + daily/weekly/monthly | live GitHub trending shortlist |
| **Package** | npm or PyPI + package name | `brief_npm_package` / `brief_pypi_package` then draft/eval |
| **Releases** | repo + two tags | `brief_repo_release_diff` then draft/eval |
| GitHub | `owner/name` + brief type | guided orchestrate (+ releases/security on risks) |
| Docs | public URL | fetch + brief |
| Compare | two repos | side-by-side |
| Corpus | none | bundled `mcp/corpus` docs |

Auto goals like “Brief the npm package zod” also invent `source_kind: package`. Release deltas use `brief_repo_release_diff`.

## Verify

```bash
npm test
curl -s http://127.0.0.1:3108/health
curl -s -X POST http://localhost:3000/api/brief-run \
  -H 'content-type: application/json' \
  -d '{"source":"auto","goal":"Brief facebook/react risks","question":"Brief facebook/react risks"}'
```

CI runs the same suite on every push/PR (`.github/workflows/ci.yml`).

A weekly smoke test (`.github/workflows/smoke-live.yml`) wakes the deployed backend and checks that `brief_eval` still verifies a fixed set of citations. Run it locally with `cd backend && uv run --frozen python scripts/smoke_live.py`. Changes to the checker are listed in [CHANGELOG.md](./CHANGELOG.md).

**Render:** deploy with the root `Dockerfile` (Python MCP). After deploy, `/health` should show `"runtime":"python"` and `"version":"0.10.0"`.

**Vercel:** point `MCP_URL` at that Render `/mcp` endpoint.

**Optional Supabase sync:** create a free project, run [`supabase/schema.sql`](./supabase/schema.sql), enable the GitHub auth provider (callback URL `https://<project>.supabase.co/auth/v1/callback`), and set `NEXT_PUBLIC_SUPABASE_URL` + `NEXT_PUBLIC_SUPABASE_ANON_KEY` on Vercel. Without those env vars the desk stays guest-only.

## Citation checker benchmark

`brief_eval` marks a citation verified when its token shows up in the evidence pack. To measure how well that works, `backend/scripts/make_citation_cases.py` builds 48 seeded cases: 8 evidence packs in the shape `brief_repo_ask` returns (fictional repos), each with 2 drafts that cite only real tokens and 4 drafts that each plant one made-up citation. `backend/scripts/run_citation_benchmark.py` scores them and writes `backend/tests/golden/citation_results.json`.

```bash
npm run test:citations
```

Results before and after tightening the checker:

| Fake citation type | Before | After |
| --- | --- | --- |
| Issue number not in the pack | 5/5 | 5/5 |
| File path that fits the layout but isn't listed | 5/5 | 5/5 |
| Issue number whose digits appear elsewhere (stars, dates) | 0/5 | 5/5 |
| Real repo's issue URL with a made-up number | 0/5 | 5/5 |
| Release URL for a tag that doesn't exist | 0/4 | 4/4 |
| Sibling repo under the same owner | 0/4 | 4/4 |
| Docs URL on a host the pack never mentions | 0/4 | 4/4 |

The first version caught 10 of 32 fakes. It accepted any URL that shared a path segment longer than 4 characters with the pack (`github.com` alone qualified), matched issue numbers as bare digits anywhere, and verified a repo when its owner and name each appeared somewhere. It also read strings like `tag/v2.7.0` inside release URLs as `owner/name` refs, so 4 faked drafts failed for that reason while their fake was marked verified.

The checker now requires:

- URLs: the normalized URL is in the pack, or it is a parent of a pack URL at least `owner/name` deep.
- Issues: `#N`, a `"number": N` field, `issue N` or `PR N`, or an `/issues/N` or `/pull/N` URL. Bare digits don't count.
- Repos: the whole `owner/name` token, so `acme/widget` doesn't match `acme/widget-ui`.
- Repo refs are read only from text outside URLs.
- Repo URLs match with or without a trailing `.git`, since registries give repos as git URLs.
- Slashed words that can't be repos are not read as repo citations: GitHub path words (`releases/1.2`, `issues/items`), numbers and dates, rule codes (`PLR1733/PLR1736`) and pairs of plain capitalized words (`Critical/High`). Lowercase pairs like `state/topology` are still checked, because a made-up repo looks the same.
- Field references such as `security.count: 0`, `releases.items[0]` or the range `releases.items[1-3]` must name a path that exists in the evidence JSON, and any value given must match it. A range needs every item in it to exist and takes no value.
- A URL ends at a backslash, so a JSON-escaped newline in the evidence doesn't hide it.
- An unverified URL that starts an evidence URL (`issues/198` for `issues/19841`) gets that evidence URL as a `suggestion`. The revise step passes the unverified citations and suggestions to the model, so it can fix the link instead of guessing again.

All 32 fakes are caught now, with no false alarms on the 144 real citations, and every one of the 48 drafts gets the right pass or fail. The fake types and the fixes came from the same person, so 32/32 says the known holes are closed. It doesn't say the checker catches fabrications it wasn't designed around. Paraphrased citations, such as a correct issue described with the wrong title, still pass, because the checker only looks at tokens.

The drafts are templated, not model output, so these numbers describe the checker against known fabrications, not how often a model fabricates.

## Real drafts

To see how real model output fares, `scripts/measure-citations.ts` ran the production pipeline on 30 public repos on 2026-12-18 and scored every citation. Details, data and limits are in [docs/citation-measurement](./docs/citation-measurement/README.md).

- The live check only looked at the first 1,200 characters of the evidence, while the model saw 8,000. It marked 83% of first-draft citations unverified, and two thirds of all citations were in the evidence it never read. It failed all 30 first drafts, so every run paid for a revision that changed the draft in only 12.
- By hand, 2 of 386 final-draft citations pointed at something the model was not shown.
- The check now reads the same 8,000 characters as the model.
- A rerun with the fixes on all 30 repos (26 on 2026-12-19, the last 4 on 2026-12-20 after Groq's daily cap): 21 first drafts passed instead of 0, 9 briefs needed a revision instead of 30, and model calls fell from 60 to 39. 2 citations in 30 briefs pointed somewhere wrong, both shortened links.
- On 2026-12-19 the checker stopped misreading slashed prose and evidence field names. Rescoring the same drafts, 19 of 30 first drafts now pass instead of 5, and final drafts go from 63 unverified citations to 20. All 20 are cases the hand check also flagged.

## Stack

| Layer | Notes |
|---|---|
| UI | CopilotKit React + control panel (Next.js / Vercel) |
| Run path | `/api/brief-run` (deterministic) |
| Tools backend | Python MCP Streamable HTTP (`backend/`) |
| Web | DuckDuckGo Instant Answer |
| Corpus | `mcp/corpus/*.md` |
| Eval | Free heuristic rubric |

## License

MIT. See [LICENSE](./LICENSE).
