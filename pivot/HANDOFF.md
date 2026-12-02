# PIVOT: summary for Mason and Yewon (Tue Dec 1)

## The result (held-out, primary, tag `pivot-primary-results`)
20 questions, 3 trials, 60 runs per cell.

| | A0 closed book | A1 shell | A2 tables | B tool | A1 to B (95% CI) |
|---|---|---|---|---|---|
| luna | 68.3% | 70.0% | 81.7% | **90.0%** | +20.0 points (3.3 to 38.3) |
| terra | 73.3% | 73.3% | 86.7% | **91.7%** | +18.3 points (3.3 to 35.0) |

- The tool helps. **The 95% target is missed on both models.**
- "The smaller model gains more" is **not shown**: the gains differ by 1.7 points (CI -15 to
  +17, not pre-specified).
- **The token target is missed**: B vs A1 per correct answer, luna 6,742 vs 4,942 and terra
  5,604 vs 3,003.
- 11 B losses, all read: 6 are one ambiguous question (b7240), 2 are luna not submitting, 3
  are rounding or not calling the tool.

## Read before you present
- `RUNBOOK.md`: everything that went wrong. Claude at first excluded and reran real
  failures in dev (fixed before the freeze), saw partial held-out scores twice, and
  recommended the 429 rule after seeing some. The site says so. Know it before you are asked.
- A 30 s API timeout (in `provider.py`, never in the plan) failed 6 held-out runs, all in A0
  and A1. Without those, luna's gain would be about 16 points.
- b7240's wording is ambiguous; the score stands, and "94.7% / 96.5% without it" is exploratory.
- Two of luna A1's three failures on the showcase question were timeouts.
- The site's AI-disclosure paragraph has a bracketed note. **Only you and Yewon can fill it
  in**: who did what, and whether you reviewed it.

## Decisions for you
1. Is the writeup's account of the AI assistance accurate and complete? Edit before publishing.
2. Keep the slides' claim order, or lead with the miss? (They lead with 90% and "missed".)
3. Follow-ups: a nudge when a model answers without submitting, and a retry for the 30 s
   timeout. Not run. Both are agent changes, need about 2 hours of laptop time each, and
   would be exploratory. Two submissions lost out of 60 is the most the first could fix.
4. `docs/` also has `BOOTSTRAP_PLAN.md`, `NEXT_STEPS.md` and `OVERNIGHT_2026-11-07_CHANGES.md`,
   which become public with Pages. `pivot/results/*_trials.csv` are public once pushed.
5. Whether to ask Kris about 5 trials. We ran 3.

## Push and publish (your repo, when you are ready)
```bash
cd "/Users/masonmines/VSCode Projects/590_agents/.claude/worktrees/pivot-final-a9cf11"
```
```bash
git push -u origin claude/pivot-final-a9cf11
```
```bash
git push origin pivot-final-v1 pivot-final-v1-amended pivot-primary-results
```
Then on GitHub: Settings > Pages > Deploy from a branch > `claude/pivot-final-a9cf11` > `/docs`.

## Draft to Yewon
> Hi Yewon! The PIVOT runs are done. We have the writeup, deck (19 slides, presenter view with
> N), and results. Headline: the tool takes luna 70% to 90% and terra 73% to 92% on held-out
> questions, but we miss our 95% target, and the smaller model doesn't clearly gain more. I
> used Claude heavily for the last push. It wrote the arms, runner, analysis and drafts, and
> it made some mistakes it logged in pivot/RUNBOOK.md. Please review your half (slides 5 to
> 10, 15, 17 and the harness text) and the AI disclosure. Your shell, run limits, status
> checks and redaction are merged and credited; tell me if I've got anything wrong. Talk is
> Fri Dec 4 (our 12–3 PM slot). Free to rehearse Wednesday 5–6:30 or Thursday night?

## Draft to Kris (optional)
> Hi Kris, our PIVOT final run finished: 480 held-out trials (3 per question, not the 5 we
> first planned), on luna and terra. One 429 ("exceeded token rate limit") stopped it on
> Monday night; it finished after we added a cooldown. If you're able to say, is there a
> token cap we should plan around for the paper runs? Thanks! Mason and Yewon
