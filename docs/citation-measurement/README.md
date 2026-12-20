# Citation measurement, 2026-12-18

How often do real model drafts cite something that isn't in the evidence, and how well did the live check score them?

## Setup

- 30 popular public repos in several languages (list in `scripts/measure-citations.ts`), one run each.
- Source `github`, mode `risks`, question "What are the biggest risks and open issues right now?", the same as the GitHub demo on the desk.
- Model `qwen/qwen3.8-27b` on Groq, the production default, temperature 0.2. The production pipeline in `lib/brief-run.ts` ran against a local copy of the MCP backend.
- Every citation in the first draft and in the revised draft was scored twice:
  - **live:** what the site did until this date, `brief_eval` against the first 1,200 characters of the evidence.
  - **seen:** `brief_eval` against the 8,000 characters the model was shown.

Files:

- `runs.jsonl`: one row per repo, with both drafts, both scores and the evidence the model saw.
- `summary.json`: produced by `backend/scripts/summarize_citation_runs.py`.
- `hand-check.json`: my label for each final-draft citation the script could not place.

## Results

First drafts had 396 citations.

| Bucket | Citations | Share |
| --- | --- | --- |
| Verified by the live check | 68 | 17% |
| Missed by the live check, but in the 8,000 characters the model saw | 265 | 67% |
| Field names from the evidence JSON, such as `gather.security` | 20 | 5% |
| None of the above | 43 | 11% |

The live check failed all 30 first drafts, so every run paid for a revision. Scored against the evidence the model saw, 5 of 30 pass. The revision changed the draft in 12 of 30 runs, and the "none of the above" count only went from 43 to 42.

I read the 42 left in the final drafts by hand:

| Label | Count | Example |
| --- | --- | --- |
| Evidence field with its value or index | 19 | `open_issues: 2790` |
| Not a citation: prose with a slash, read as `owner/name` | 16 | `iOS/Android`, `Critical/High` |
| In the evidence with different escaping | 3 | `color-mix()`, `Expr.str.find(_many)` |
| In the evidence, missed because a JSON `\n` escape is glued to the URL | 1 | a `nodejs/node` PR URL |
| Bare host, rejected by design | 1 | `https://github.com` |
| Unsupported | 2 | `flake8-bugbear`; a uv release link to tag `0.13` when the tag is `0.13.17` |

So 2 of 386 final-draft citations (in 2 of 30 briefs) point at something the model was not shown. The rest of what the live check flagged came from the check, mostly from the 1,200-character cut-off.

## What changed

`lib/brief-run.ts` now gives `brief_eval` the same 8,000 characters it gives the model. With that, the example brief on the desk passes on the first draft with all 6 citations verified and no revision.

On 2026-12-19 the checker also stopped two kinds of false alarm from the hand check. Slashed words that can't be repos (`releases/0.168.1`, `2026-12-16/17`, `Critical/High`) are no longer read as repo citations, and field references like `security.count: 0` are checked against the evidence JSON, path and value. A URL also ends at a backslash now, which fixes the nodejs case. Rescoring the same 30 runs against the evidence the model saw (no new model calls):

| | Before | After |
| --- | --- | --- |
| First drafts passing | 5 of 30 | 19 of 30 |
| Final drafts passing | 6 of 30 | 20 of 30 |
| Unverified citations in final drafts | 63 | 20 |

Of the 42 hand-checked cases, 22 are cleared: 11 field references, 10 slashed words and the nodejs URL. The 20 still flagged are the 2 unsupported citations, the 3 reworded ones, the bare `github.com`, 6 lowercase slashed words like `state/topology`, and 8 field references to paths that don't exist, such as `gather.releases.items[0]` where the evidence has `gather.releases.releases[0]`. The fake-citation benchmark is unchanged at 32 of 32 caught.

## Rerun on 2026-12-19

The same 30 repos and question ran again through the production pipeline with all of the fixes above, plus the GitHub issue search fix from the same day. The data is in `runs-2026-12-19.jsonl`. 26 runs finished that day. The last 4 (airflow, grafana, home-assistant, redis) hit Groq's free-tier limit of 200,000 tokens per day, so they ran on 2026-12-20 with the same model and question and the fallback model turned off. The table covers all 30.

| 30 repos | 2026-12-18 | 2026-12-19 |
| --- | --- | --- |
| First drafts passing the live check | 0 | 21 |
| Briefs sent for a revision | 30 | 9 |
| Model calls | 60 | 39 |
| First-draft citations | 396 | 399 |
| Marked unverified, first drafts | 328 | 16 |
| Marked unverified, final drafts | 319 | 14 |
| Evidence with issues or PRs in it | 15 | 28 |
| Final drafts citing an issue or PR | 19 | 22 |
| Average run time | 10.2 s | 7.9 s |

The 4 repos run on 2026-12-20 were scored by that day's checker, which has the two fixes described below. Their revisions also used the 2026-12-20 revise prompt, which lists the failed citations. 2 of the 4 passed on the first draft.

The model cited about as much as before. What changed is that the check now agrees with what it was shown, so most briefs skip the revision, and the issue search now gives nearly every risks brief real issues to cite.

Two checker misses showed up in the rerun and are fixed: a backticked issue number like `` `#2692` `` was also read as a code span and failed, and a code span with quotes failed against JSON that escapes them. With those fixed, 22 of the 30 first drafts pass and 12 final-draft citations stay unverified. By hand:

| Label | Count | Example |
| --- | --- | --- |
| Wrong link | 2 | `https://github.com/oven` (cut short), `issues/198` where the evidence has 19841 |
| Built from a real ID | 1 | an advisory URL made from a GHSA ID in the evidence |
| Discussion number | 1 | `#15849` is a GitHub discussion, not an issue or PR |
| Reworded | 2 | `<svelte:window>` for `<svelte:window bind:focused>` |
| Not a citation | 5 | `Medium/CVE-2026-42567`, `positives/negatives` |
| Index range | 1 | `gather.ask.releases.items[1-3]`, a range over release items that exist. The checker reads ranges since 2026-12-20, so this one now passes. |

So 2 citations in 30 briefs point somewhere wrong. Both are links the model shortened, and both fail the check as they should.

## Limits

- One run per repo, one model, one question type. Read the numbers as this setup, not as a rate for models in general.
- "Supported" means the cited token is in the evidence. It does not mean the sentence around it is right.
- The hand labels are mine, and the same person wrote the checker.
- Lowercase slashed prose like `state/topology` is still read as a repo citation, since a made-up repo is written the same way. Pairs of plain capitalized words are skipped, so a made-up repo written like `Quill/Stack` would go unchecked.
- 4 of the 30 repos in the rerun ran a day later than the rest, because Groq's free tier allows 200,000 tokens a day for this model, which is less than two full runs.
- Each repo ran once per day, and the open issues on each repo changed between the two days, so the evidence was not identical.

## Rerun

```bash
GITHUB_TOKEN="$(gh auth token)" npx tsx scripts/measure-citations.ts
cd backend && uv run --frozen python scripts/summarize_citation_runs.py
```

The run needs a Groq key in `.env.local`. On the free tier the binding limit is 200,000 tokens a day for this model, which one full run of 30 repos comes close to. Pass an output path as the first argument to write a new file. The script skips repos already in that file, so delete failed rows before resuming.
