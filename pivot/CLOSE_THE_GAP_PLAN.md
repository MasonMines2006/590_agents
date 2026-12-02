# Close the gap (Dec 2, 2026): plan written before any run. EXPLORATORY.

Written and committed by Claude **before the first trial of this experiment started**, for the
January NURETH-22 paper. Nothing here touches Friday's talk, the frozen tags (`pivot-final-*`,
`pivot-primary-results`) or `pivot/results/`. Every number this produces is **exploratory, dev set
only**, and reported separately from the primary result.

## Why: what the 72 wrong B / Bv2 runs were

`pivot/close_the_gap/classify_misses.py` gives each wrong run (888 scored B-family runs: dev B,
primary B, overnight B, v2 Bv2) one root cause. These are old results, read before this plan.

| Bucket | Runs | What happened | Fix tested here |
|---|---|---|---|
| eval (wording) | 31 | "improve thermal efficiency by 3 percent" read as 3% relative; key = 3 points | benchmark fix (wording) |
| harness | 20 | 19 luna runs answered in text and never called submit_answer (all in B, none in Bv2); 1 time limit | already fixed in Bv2 (submit reminder) |
| model | 13 | 12 rounded or approximated away from the key (7 of them had the right value from the tool, e.g. 18.7 submitted as 20 when the stem says "approximate"); 1 arithmetic slip (10x) | B3p prompt rules, B3v check |
| tool gap | 8 | inches Hg vacuum converted by hand: 5 used 1 in Hg = 0.5 psi; 3 gave the tool 1.92 in Hg absolute as 1.92 psia | B3t helper |

## Two separate fixes

1. **Fix the benchmark** (sibling repo, branch `fix/ambiguous-efficiency`, commit `e613e71`): the
   free-numeric Harbor instruction for `generator_output` now says "by N percentage points".
   Re-exporting changed exactly 4 `instruction.md` files (dev and final b7240 / b7700); keys and
   every other task are unchanged. All new runs below use the fixed dev tasks
   (`nureth22-gfe-variants-fix-efficiency/exports/harbor`).
2. **Fix the agent** (this branch, commit `f3f3ab0`): three new arms, a ladder on Bv2, so each
   neighbouring pair isolates one change. Old arms are byte-for-byte unchanged (a test pins the
   SHA-256 of each one's prompt and tool list).

| Arm | = | Adds |
|---|---|---|
| Bv2 | (existing) | B + submit reminder + patient API client. **The baseline.** |
| B3p | Bv2 + | precision rules in the prompt: every number from a tool (steam_properties for properties, python3 for arithmetic), submit unrounded even if the question says "approximately", psig and inches Hg vacuum are not absolute |
| B3t | B3p + | `convert_pressure` tool: psia, psig, inches Hg absolute, inches Hg vacuum (pint's exact factors) |
| B3v | B3t + | one check: the first valid submit_answer is written but provisional; the model is asked to re-derive the number once; a second submit_answer (or stopping) makes it final |

**Majority vote** is not a separate arm: it is computed from the 3 independent trials each arm
already has (see analysis 4). That equals a k = 3 vote agent at 3x the tokens, without spending them.

## Runs (dev set only, never held-out)

| Part | Arms | Models | Tasks | Trials | Runs |
|---|---|---|---|---|---|
| 1 wording check | Bv2 | luna, terra | dev b7240, b7700 with the ORIGINAL wording | 3 | 12 |
| 2 main | Bv2, B3p, B3t, B3v | luna, terra | all 54 dev tasks, FIXED wording | 3 | 1,296 |

Total 1,308 runs (cap was about 1,500). Runner: `pivot/close_the_gap/run_dev.py`, which reuses
`run_final.Runner` unchanged: balanced rounds (one more trial per task in every cell before the
next round), 6 trials at once, 429 cooldowns (2, 4, 8, 15 min). It stops for good on exhausted
quota, 401/403, an awake hour with no graded trial, more than 8 cooldowns in total, or 3 jobs in a
row where at least half the trials ended in an exception. It refuses to start a job if the agent
code changed since it began. Part 1's job folders are moved to `pivot/jobs/orig_wording/`.

## Rules

- Exclusion: `analyze_pivot.is_infra`, unchanged (never started, cancelled, asleep or offline, 429).
  Sleep intervals for these runs are saved to `pivot/close_the_gap/sleep_intervals.json`.
  Excluded counts are reported per cell. Each cell keeps its first 3 scored trials per task.
- **No score is read until every trial of part 2 is graded** (part 1 is read at the same time).
  The runner and planner only ask which trials are missing.
- Tasks are the unit of analysis: intervals for gains resample whole tasks (bootstrap, 10,000,
  seed 590). Accuracy intervals are Wilson 95% on runs.

## Analyses, fixed now (`pivot/close_the_gap/analyze.py`, written before any result is read)

1. Accuracy per arm x model, Wilson 95% CI (n = 162 runs per cell); pass^3 (share of tasks right in
   all 3 trials).
2. Paired gain vs Bv2, per model and pooled over both models (mean over tasks of the per-task
   difference in accuracy), bootstrap 95% CI over tasks. Also each ladder step: B3p - Bv2,
   B3t - B3p, B3v - B3t.
3. Tokens per correct answer (input + output tokens / correct runs) and mean model calls per run.
4. Vote of 3 (ceiling check): per task, the median of the 3 submitted numbers (missing answers
   dropped; none left = wrong), graded with the task's tolerance. Accuracy over 54 tasks.
5. Root-cause buckets of every wrong run, per cell (same rules as `classify_misses.py`, plus
   "unclassified" when none fits), and the list of tasks that still fail in the best arm.
6. Benchmark fix: Bv2 on the two generator_output dev tasks, original vs fixed wording, per model
   (6 vs 6 runs). Descriptive only.

## What counts as a win (decided now)

- An agent fix is **worth carrying into the NURETH held-out runs** if, against Bv2 on the same 54
  tasks: the pooled paired gain is at least **+1.0 point**, neither model's gain is below
  **-1.0 point**, and tokens per correct rise by at most **50%**. It is a **clear win** if the pooled
  95% CI also excludes 0. If two arms qualify, carry the smaller one unless the larger is at least
  +1.0 point better than it (pooled).
- Expected limit, said in advance: with Bv2 likely near 95-98% on dev after the wording fix, there
  are only a few wrong runs left per cell, so a clear win is unlikely even if a fix works. The
  root-cause table is the stronger evidence.
- **100%** means every one of 162 runs right in a cell. Analysis 5 lists what still blocks it.

## Caveats to report with any result

- Dev tasks were run before (Nov 28-30, arms A0-B), so they are not fresh; they are the place to
  choose fixes, and dev accuracy will flatter the fixes.
- The fixes were designed after reading wrong runs on the **held-out** sets (primary, extension,
  replicate, v2). Those 54 held-out questions are therefore no longer a clean test of these fixes.
  A fresh held-out set (new seed) is the clean test for the paper.
- Different day and API load from the November runs; concurrency 6 for every cell here.
