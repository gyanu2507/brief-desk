# Changelog

Notable changes to the citation checker and the deployed desk. Earlier history is in `git log`.

## 2026-12-20

### Changed

- A server instance remembers a model's daily cap for as long as Groq said it lasts (10 minutes when Groq gives no wait), so later runs go straight to the fallback instead of spending a request on the refusal. A cold start forgets it.
- When the main model (`qwen/qwen3.8-27b`) is out of Groq's daily token or request quota, the draft and the revision move to a fallback model, `openai/gpt-oss-20b` by default (`BRIEF_RUN_FALLBACK_MODEL`, `none` turns it off). Groq's quotas are per model, so the site keeps writing briefs. The run status names the fallback. On 5 repos its first drafts had 3 unverified citations out of 54. `openai/gpt-oss-120b` had 15 out of 67, so it isn't the default.
- A daily cap is no longer retried with backoff inside the request. Before, a capped run waited 8, 16 and 24 seconds between retries that could not succeed, then failed. If every model is capped, the error now says it's the daily quota and roughly when it frees up, instead of "wait a few seconds, then Retry".
- The revise step now tells the model which citations failed. Before, it only asked the model to "revise using the evidence", so the model had to guess what was wrong. The revise prompt now lists each unverified citation (up to 8) and the eval's other revision notes.
- An unverified URL that is a cut-down version of an evidence URL gets that evidence URL back as a `suggestion`, both in the eval output and in the revise prompt. For example `issues/198` gets `issues/19841`, and `github.com/oven` gets `github.com/oven-sh/bun`. The shortest matching evidence URL wins, and a bare host gets no suggestion. Both wrong links in the 2026-12-19 rerun were this kind. Verification itself is unchanged: the benchmark still catches 32 of 32 fakes with no false alarms.
- URLs end at CJK and fullwidth brackets like `【】` and `（）`. The gpt-oss models wrap links in them, and the closing bracket was read as part of the URL, which failed 6 real links in one bun brief.
- Field references accept a range of list items, like `releases.items[1-3]`. A range is verified only when every item in it exists (and carries the rest of the path, for `items[0-3].tag`), and a value can't be matched against a range. This clears the one new false alarm from the last 4 measurement repos, so 11 final-draft citations in the 30 stay unverified instead of 12. The benchmark is unchanged at 32 of 32 fakes caught and 0 of 144 real citations flagged.
- The measurement rerun now covers all 30 repos. The 4 that hit Groq's daily cap on 2026-12-19 ran on 2026-12-20: 21 of 30 first drafts pass instead of 0, and model calls are 39 instead of 60.

## 2026-12-19

### Fixed

- GitHub issue search works again on the deployed backend. GitHub now answers a search without `is:issue` or `is:pr` with a 422, so every GitHub brief on the live site got no issues or PRs. Searches now ask for both kinds, with advanced search on so `OR` is read as an operator, and fall back to issues alone if GitHub refuses that.
- The citation checker no longer reads slashed words that can't be repos as repo citations: GitHub path words like `releases/1.2`, numbers and dates, rule codes like `PLR1733/PLR1736`, and pairs of plain capitalized words like `Critical/High`.
- Field references like `security.count: 0` or `releases.items[0]` are verified when the path exists in the evidence JSON and any value given matches. Evidence cut off at the size cap falls back to matching the keys and the last key's value.
- A URL followed by a JSON-escaped newline in the evidence now matches. The backslash used to be read as part of the URL.
- A backticked issue number (`` `#2692` ``) is checked as an issue, not as a code span that fails. Code spans also match evidence JSON that escapes their quotes.
- A rerun of the measurement with these fixes: on 26 repos, 19 first drafts passed instead of 0 and model calls fell from 52 to 33.
- Rescoring the 30 measured runs with these fixes, 19 of 30 first drafts pass instead of 5. See [docs/citation-measurement](./docs/citation-measurement/README.md).
- When the words of a question match nothing (every word must match, so a whole question usually does), the search now falls back to the repo's open issues and PRs instead of returning none.

## 2026-12-18

### Fixed

- `brief_eval` now checks citations against the same 8,000 characters of evidence the model is shown. It used to get only the first 1,200, so correct citations from later in the evidence were marked unverified and every brief was sent for a revision. On 30 real runs that cut-off accounted for 265 of 396 first-draft citations. See [docs/citation-measurement](./docs/citation-measurement/README.md).
- Repo citations now match registry git URLs. npm and PyPI give a package's repo as `git+https://github.com/owner/name.git`, and the checker used to keep the `.git`, so a draft citing `https://github.com/owner/name` or `owner/name` was marked unverified against that evidence. URLs now drop a trailing `.git` before comparison, and repo tokens accept one. `owner/name.gitignore` and shorter names still don't match.
- A URL inside backticks no longer takes the closing backtick with it, which also left the citation unverified.

All three fixes raise citation scores, the cut-off fix by far the most. Scores from before this date are lower for that reason alone, so don't compare them directly with newer runs. The seeded benchmark is unchanged: 32/32 fakes caught, 0 of 144 real citations flagged.

### Added

- An example brief, captured from a real run, fills the empty chat until the visitor runs or restores something, so the page shows a result while the backend wakes up. Recapture it with `scripts/capture-example-brief.ts`.
- `scripts/measure-citations.ts` and `backend/scripts/summarize_citation_runs.py` measure citations in real drafts. `runBriefPipeline` takes an `onEval` hook for that.
- Weekly live smoke test (`.github/workflows/smoke-live.yml`). It wakes the Render backend, checks `/health` and the tool list, and calls `brief_eval` with a fixed draft whose citations must all verify.

## 2026-11-30

### Changed

- Tightened the citation checker and added the seeded citation benchmark. Fakes caught went from 10/32 to 32/32. See "Citation checker benchmark" in the README.
