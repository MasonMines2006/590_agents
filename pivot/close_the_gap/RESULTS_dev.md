# Close the gap: dev-set results (EXPLORATORY)

## 1. Accuracy per arm and model (54 dev tasks x 3 trials; Wilson 95% CI)

| Arm | Model | Correct / n | Accuracy (95% CI) | pass^3 | Tokens / correct | Model calls / run | Excluded (infra) |
|---|---|---|---|---|---|---|---|
| Bv2 | gpt-5.6-luna | 162/162 | 100.0% (97.7%-100.0%) | 100.0% | 6,161 | 3.5 | 6 |
| Bv2 | gpt-5.6-terra | 158/162 | 97.5% (93.8%-99.0%) | 94.4% | 5,503 | 3.2 | 0 |
| pivot_b3p | gpt-5.6-luna | 159/162 | 98.1% (94.7%-99.4%) | 96.3% | 8,771 | 4.4 | 0 |
| pivot_b3p | gpt-5.6-terra | 160/162 | 98.8% (95.6%-99.7%) | 96.3% | 8,083 | 4.2 | 0 |
| pivot_b3t | gpt-5.6-luna | 162/162 | 100.0% (97.7%-100.0%) | 100.0% | 9,573 | 4.4 | 0 |
| pivot_b3t | gpt-5.6-terra | 162/162 | 100.0% (97.7%-100.0%) | 100.0% | 8,911 | 4.2 | 0 |
| pivot_b3v | gpt-5.6-luna | 162/162 | 100.0% (97.7%-100.0%) | 100.0% | 13,623 | 5.9 | 0 |
| pivot_b3v | gpt-5.6-terra | 162/162 | 100.0% (97.7%-100.0%) | 100.0% | 12,198 | 5.5 | 0 |

## 2. Paired gain (points; mean over tasks of the per-task accuracy difference; bootstrap 95% CI over tasks)

| Comparison | luna | terra | pooled | Tokens / correct vs base (pooled) | Verdict |
|---|---|---|---|---|---|
| pivot_b3p - Bv2 | -1.9 (-4.9 to +0.0) | +1.2 (-1.2 to +3.7) | -0.3 (-1.5 to +0.9) | x1.44 | no |
| pivot_b3t - Bv2 | +0.0 (+0.0 to +0.0) | +2.5 (+0.0 to +5.6) | +1.2 (+0.0 to +2.8) | x1.58 | no |
| pivot_b3v - Bv2 | +0.0 (+0.0 to +0.0) | +2.5 (+0.0 to +5.6) | +1.2 (+0.0 to +2.8) | x2.21 | no |
| pivot_b3t - pivot_b3p | +1.9 (+0.0 to +4.9) | +1.2 (+0.0 to +3.1) | +1.5 (+0.0 to +3.7) | x1.10 | - |
| pivot_b3v - pivot_b3t | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | x1.40 | - |

## 4. Vote of 3 (median of each task's 3 answers; ceiling check)

| Arm | luna | terra |
|---|---|---|
| Bv2 | 54/54 = 100.0% | 53/54 = 98.1% |
| pivot_b3p | 53/54 = 98.1% | 54/54 = 100.0% |
| pivot_b3t | 54/54 = 100.0% | 54/54 = 100.0% |
| pivot_b3v | 54/54 = 100.0% | 54/54 = 100.0% |

## 5. Root causes of the wrong runs

| Arm | Model | Bucket | Detail | Runs |
|---|---|---|---|---|
| ? | gpt-5.6-luna | unclassified | no rule matched | 3 |
| ? | gpt-5.6-terra | tool gap | inHg vacuum converted by hand, wrong pressure | 1 |
| ? | gpt-5.6-terra | unclassified | no rule matched | 1 |
| Bv2 | gpt-5.6-terra | eval | read 'efficiency by N percent' as N% relative (key: N points) | 1 |
| Bv2 | gpt-5.6-terra | model | rounded away from the computed value (the tool's Tsat gave the key) | 1 |
| Bv2 | gpt-5.6-terra | tool gap | inHg vacuum -> psia by hand with a rounded factor (tool takes psia) | 2 |

Every wrong run:

| Arm | Model | Task | Key | Submitted | Stop | Bucket |
|---|---|---|---|---|---|---|
| ? | gpt-5.6-terra | pivot-dev-b1876-s22-v0 | 17.0712 | 43.363 | submitted | tool gap: inHg vacuum converted by hand, wrong pressure |
| ? | gpt-5.6-luna | pivot-dev-p273-s22-v0 | 4.6858 | 4.5 | submitted | unclassified: no rule matched |
| ? | gpt-5.6-luna | pivot-dev-p273-s22-v0 | 4.6858 | 4.500000000000001 | submitted | unclassified: no rule matched |
| ? | gpt-5.6-terra | pivot-dev-p273-s22-v0 | 4.6858 | 4.471925133689839 | submitted | unclassified: no rule matched |
| ? | gpt-5.6-luna | pivot-dev-p6939-s22-v0 | 7026.6838 | 7026467.044622186 | submitted | unclassified: no rule matched |
| Bv2 | gpt-5.6-terra | pivot-dev-b1484-s22-v0 | 20.759 | 23 | submitted | model: rounded away from the computed value (the tool's Tsat gave the key) |
| Bv2 | gpt-5.6-terra | pivot-dev-b7240-s22-v0 | 1424.0 | 1358.5 | submitted | eval: read 'efficiency by N percent' as N% relative (key: N points) |
| Bv2 | gpt-5.6-terra | pivot-dev-p273-s22-v0 | 4.6858 | 4.5 | submitted | tool gap: inHg vacuum -> psia by hand with a rounded factor (tool takes psia) |
| Bv2 | gpt-5.6-terra | pivot-dev-p273-s22-v0 | 4.6858 | 4.47 | submitted | tool gap: inHg vacuum -> psia by hand with a rounded factor (tool takes psia) |

## B3v: what the check did (per run, both models)

- kept the same value (right): 300
- changed: right -> right: 24

## 6. Benchmark wording fix: Bv2 on the two generator_output dev tasks

| Model | Original wording | Fixed wording |
|---|---|---|
| gpt-5.6-luna | 0/6 | 6/6 |
| gpt-5.6-terra | 0/6 | 5/6 |

Grader check: 0 runs where the tolerance rule and Harbor's reward differ.
