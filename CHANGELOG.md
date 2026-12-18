# Changelog

Notable changes to the citation checker and the deployed desk. Earlier history is in `git log`.

## 2026-12-18

### Fixed

- Repo citations now match registry git URLs. npm and PyPI give a package's repo as `git+https://github.com/owner/name.git`, and the checker used to keep the `.git`, so a draft citing `https://github.com/owner/name` or `owner/name` was marked unverified against that evidence. URLs now drop a trailing `.git` before comparison, and repo tokens accept one. `owner/name.gitignore` and shorter names still don't match.
- A URL inside backticks no longer takes the closing backtick with it, which also left the citation unverified.

Both fixes raise citation scores for drafts about packages whose registry entry links the repo as a git URL. Scores from before this date can be lower for that reason alone, so don't compare them directly with newer runs. The seeded benchmark is unchanged: 32/32 fakes caught, 0 of 144 real citations flagged.

### Added

- Weekly live smoke test (`.github/workflows/smoke-live.yml`). It wakes the Render backend, checks `/health` and the tool list, and calls `brief_eval` with a fixed draft whose citations must all verify.

## 2026-11-30

### Changed

- Tightened the citation checker and added the seeded citation benchmark. Fakes caught went from 10/32 to 32/32. See "Citation checker benchmark" in the README.
