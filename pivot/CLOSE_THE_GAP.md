# Closing the gap from ~92% toward 100% (Dec 2, 2026)

> **DONE Dec 3, 02:25 ET (all 1,296 dev runs graded), exploratory. Results: `close_the_gap/RESULTS_dev.md`.** Earlier note: Mason paused all runs on Dec 2 at about 16:40 ET. Round 1
> of 3 is finished for every cell; rounds 2 and 3 have not run. **No accuracy has been read or
> reported for these runs**: the committed plan (`CLOSE_THE_GAP_PLAN.md`, rule "no score is read
> until every trial of part 2 is graded") allows no interim look, so there are no results here yet.

Everything here is exploratory, on the 54 **dev** questions only, for the January NURETH-22 paper.
It changes nothing in Friday's talk, the frozen tags (`pivot-final-*`, `pivot-primary-results`) or
`pivot/results/`. Nothing has been pushed.

## What is done

| Step | Status | Where |
|---|---|---|
| Root cause of all 72 wrong B / Bv2 runs (old results) | done | `close_the_gap/classify_misses.py`, `close_the_gap/misses.csv` |
| Benchmark fix: "percentage points" wording | done, tests pass | sibling repo, branch `fix/ambiguous-efficiency`, commit `e613e71` |
| Agent fixes: arms B3p, B3t, B3v (old arms pinned byte for byte) | done, `make check` / `make test` pass | this branch, commit `f3f3ab0` |
| Plan, committed before any run | done | `CLOSE_THE_GAP_PLAN.md`, commit `e7c6d48` |
| Analysis script, committed before any result was read | done | `close_the_gap/analyze.py`, commit `bb03582` |
| Runs | **paused after round 1 of 3** | see below |
| This write-up with results | not started (needs all runs) | |

### Root causes of the 72 wrong B / Bv2 runs (from old runs, 888 scored)

| Bucket | Runs | What happened | Fix |
|---|---|---|---|
| eval (wording) | 31 | "improve thermal efficiency by 3 percent" read as 3% relative; the key adds 3 points | benchmark fix |
| harness | 20 | 19 luna runs answered in text and never called submit_answer (all arm B; Bv2 had none); 1 time limit | already fixed in Bv2 |
| model | 13 | 12 rounded or approximated away from the key (7 had the right number from the tool, e.g. 18.7 submitted as 20); 1 arithmetic slip (10x) | B3p rules, B3v check |
| tool gap | 8 | inches Hg vacuum converted by hand: 5 used 1 in Hg = 0.5 psi; 3 gave the tool 1.92 in Hg absolute as 1.92 psia | B3t helper |

## Run status when paused

Arms Bv2 (baseline), B3p, B3t, B3v; models gpt-5.6-luna and gpt-5.6-terra; 54 dev tasks with the
fixed wording; 3 trials planned per task (1,296 runs), plus a 12-run wording check.

| Part | Planned | Graded | Left |
|---|---|---|---|
| Wording check (Bv2, original wording, b7240 + b7700, both models, 3 trials) | 12 | **12** (complete) | 0 |
| Round 1: all 8 cells x 54 tasks x 1 trial | 432 | **432** (complete, every cell) | 0 |
| Round 2: all 8 cells x 54 tasks x 1 trial | 432 | 0 | 432 |
| Round 3: all 8 cells x 54 tasks x 1 trial | 432 | 0 | 432 |
| **Total** | **1,308** | **444** | **864** |

- Round 1 ran Dec 2, 14:38 to 16:39 ET, 6 trials at once, with **no 429 cooldowns and no
  exceptions**.
- Round 2 had started one job (luna Bv2, tasks b1484, b1876, b3173, b3378, b3778, b3873) when it was
  stopped. Its 6 trials ended as `CancelledError`, which `analyze_pivot.is_infra` excludes; the
  planner will rerun those 6 tasks. Job folder: `pivot/jobs/dev-pivot_bv2-gpt-5.6-luna-20261202-163907`.
- So round 2 has **0 graded trials**; every cell has exactly 1 graded trial per task.

## How to resume later (no duplicated trials)

```bash
cd "/Users/masonmines/VSCode Projects/590_agents/.claude/worktrees/agent-ad7210bae9076c0e3"
```
```bash
uv run --locked python pivot/close_the_gap/run_dev.py --dry-run
```
This only plans (no containers): it should say every cell is "54 tasks short of 3 trials" (each
needs 2 more). Then:
```bash
uv run --locked python -u pivot/close_the_gap/run_dev.py >> pivot/jobs/close-gap-runner.log 2>&1
```

Why this does not duplicate anything: the runner asks `plan_missing.py` which tasks still have fewer
than N graded trials and works in rounds, so round 1 is skipped (every task has 1), the wording
check is skipped (its jobs are in `pivot/jobs/orig_wording/`), and the 6 cancelled trials count as
infrastructure and are rerun. About 4.5 hours of laptop time; then score with
`uv run --locked python pivot/close_the_gap/analyze.py` (it refuses until all 1,296 are graded).

Before resuming, check:
- the Mac is on wall power, Docker is running, and `pivot/jobs/PAUSE` does not exist;
- `.env` exists in this worktree (a symlink to the main checkout's `.env`; gitignored);
- the fixed tasks exist at `nureth22-gfe-variants-fix-efficiency/exports/harbor/` (gitignored). If
  not, regenerate them on branch `fix/ambiguous-efficiency` with the two `export_harbor` commands in
  that repo's README; the result differs from the original export in exactly 4 instruction files;
- the agent code is unchanged. The runner now refuses to start if `src/`, `pyproject.toml`,
  `uv.lock` or `pivot/harbor/` differ from commit `f3f3ab0`, so resumed trials cannot silently use
  a different agent from round 1.

To pause gently next time: `touch pivot/jobs/PAUSE` (the current job finishes, nothing new starts);
`rm pivot/jobs/PAUSE` continues.

Caveat for the eventual write-up: round 1 ran on Dec 2 and rounds 2-3 will run on another day,
under different API load. Rounds are balanced (every cell gets its next trial in the same round),
so cells stay comparable within a round; report the dates.
