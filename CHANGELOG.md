# Changelog

Notable changes to the citation checker and the deployed desk. Earlier history is in `git log`.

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
