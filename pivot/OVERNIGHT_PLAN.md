# PIVOT overnight follow-ups (Wed Dec 2, 2026): plan written before any run

Decided by Mason at about 00:30 ET on Dec 2, before any of these trials existed. Written and
committed by Claude **before the first trial started**. Nothing here changes the primary result
(tag `pivot-primary-results`). Everything below is a **follow-up, reported separately and labeled
exploratory**.

## Why

The primary run had 20 held-out questions. Most of its uncertainty is between questions, not between
trials of one question (luna A1: between-question variance 0.17 vs within 0.04), so more questions
shrink the interval and more trials barely do. Two follow-ups also test the two explanations we gave
for missing 95% (submit step, API timeouts) and whether the typed tool matters beyond having steam data.

## Runs, in this order (Mason's order; the replicate goes last and is the one cut if time runs out)

| # | Name | Code | Tasks | Cells | Trials | Runs |
|---|---|---|---|---|---|---|
| 1 | **Extension** | frozen (`pivot-final-v1-amended`) | the 34 held-out tasks *not* in `final_subset.txt` (`pivot/ext_subset.txt`) | luna, terra × A0, A1, A2, B | 3 | 816 |
| 2 | **Fixed agent (v2)** | branch `pivot/v2-fixes` | the 20 primary tasks | luna, terra × A1-v2, B-v2 | 3 | 240 |
| 3 | **Library arm (B′)** | branch `pivot/v2-fixes` | the 20 primary tasks | luna, terra × B′ | 3 | 120 |
| 4 | **Replicate** | frozen (`pivot-final-v1-amended`) | the 20 primary tasks (`final_subset.txt`) | luna, terra × A0, A1, A2, B | 3 | 480 |

- **v2 = two fixes, nothing else:** (a) if the model replies with text but never calls `submit_answer`,
  one nudge asks it to submit (the existing nudge covers only empty replies); (b) the API client gets a
  120 s timeout and 2 retries instead of 30 s and none. Same prompts, tools, limits and tasks.
- **B′ = A1 + `pyXSteam` installed in the shell** (IAPWS-IF97, US units) and one prompt line saying it is
  installed. No typed tool and no skill doc. B′ vs B tests the interface; B′ vs A1 tests having the data.
  The grader stays IAPWS-95 (CoolProp), so B′ is not graded against its own library.
- Speed: 6 trials at once all night, no step-down after 429s (a 429 still pauses 2/4/8/15 min).
  Stops on exhausted quota, 401/403, or an awake hour with no graded trial.

## Rules (same as the primary run)

- Exclusion: `analyze_pivot.is_infra` unchanged (never started, cancelled, asleep/offline, 429). Every
  other trial is scored. Excluded counts reported per cell.
- **No scores are read until every trial of that experiment is graded.** The runner only asks which
  trials are missing. (Claude did see the primary results; the new tasks' results are unseen.)
- Tasks are the unit of analysis; intervals resample whole tasks (bootstrap, 10,000, seed 590).

## Analyses, fixed now

1. **Extension:** per model, the A1 → B gain on the 34 tasks with its 95% CI, and accuracy per arm with
   Wilson intervals. Then the same on **all 54 held-out tasks** (primary 20 + extension 34), labeled
   "combined, exploratory". Target check: is B ≥ 95%? The ambiguous `generator_output` template is kept
   and reported both with and without it. Also A2 → B (does the tool beat tables?) and tokens per correct.
2. **v2:** B-v2 and A1-v2 vs primary B and A1 on the same 20 tasks (different night: noted as a caveat).
   Counts of `no_answer` and timeout failures before vs after. Is B-v2 ≥ 95%?
3. **B′:** B′ vs B and B′ vs A1 on the same 20 tasks, accuracy and tokens per correct.
4. **Replicate:** per cell, replicate minus primary accuracy; does the A1 → B gain's CI exclude 0 again;
   per-task agreement between nights.
5. All: tolerance sweep (accuracy at 0.1 / 1 / 2 / 5 %), descriptive only.
