# Q3 text for Gradescope (dev baseline; Mason, edit before pasting)

**Target.** At least 95% accuracy with the steam-property tool on both models. An answer is
correct if its number is within 1% (or a small absolute floor) of a key computed with
IAPWS-95. Grading is by code, with no LLM judge and no answer choices.

**Baseline tasks.** 54 development variants of public NRC GFE thermodynamics questions
(27 templates, 2 variants each), 3 trials per task, 162 runs per model. The held-out
tasks are separate.

**Baseline agent (arm A1).** Our merged harness with a shell (Python standard library), a
`submit_answer` tool, and no steam data. Models: `gpt-5.6-luna` (smaller) and
`gpt-5.6-terra` (larger). Budget per run: 15 model turns, 8,192 output tokens per call,
600 s run limit, 300 s Harbor limit, and a 30 s timeout per API call with no retry.

| Baseline (A1, dev) | Accuracy | Wilson 95% CI | Tokens/run | Tokens/correct answer | Mean agent time |
|---|---|---|---|---|---|
| gpt-5.6-luna | 69.8% (113/162) | 62.3–76.3% | 4,214 | 6,042 | 36 s at 12 runs at once |
| gpt-5.6-terra | 75.9% (123/162) | 68.8–81.9% | 2,644 | 3,482 | 36 s at 12 runs at once (9 runs at 2) |

Both are far below 95%. Most misses are wrong numbers (47 of luna's 49, 31 of terra's 39).
Terra's other misses are 7 API timeouts or rejections and 1 unsubmitted answer. Luna gave the
original exam question's printed key 8 times, terra 3. A dollar cost is not available to us.

**Caveats.** The three trials of a task are not independent, so the Wilson intervals are
somewhat too narrow. Runs that never reached the agent, that we cancelled, or that failed
while the laptop was asleep or offline are excluded (luna 35, terra 40) and were replaced by
new runs. Two of terra's scored runs read steam tables meant for another arm; that leak is
now closed. Full log of problems: `pivot/RUNBOOK.md`.
