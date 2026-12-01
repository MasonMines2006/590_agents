## PIVOT results: final set (58 trials)

| Model | Arm | n | Accuracy | Wilson 95% CI | pass^k | Tokens/run | Tokens/correct | Agent s/run | Tool calls/run | Stale key |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-5.6-luna | A1 | 20 | 75.0% | 53.1%–88.8% | 75.0% (k=1) | 4,054 | 5,406 | 26.8 | 1.6 | 0 |
| gpt-5.6-luna | B | 16 | 75.0% | 50.5%–89.8% | 75.0% (k=1) | 5,474 | 7,299 | 23.2 | 2.9 | 0 |
| gpt-5.6-terra | A1 | 20 | 75.0% | 53.1%–88.8% | 75.0% (k=1) | 2,154 | 2,872 | 21.4 | 1.4 | 0 |

### Error codes (wrong trials only)

- gpt-5.6-luna|A1: {'wrong_value': 5} · stops {'submitted': 20}
- gpt-5.6-luna|B: {'no_answer': 1, 'timeout_or_crash': 1, 'wrong_value': 2} · stops {'submitted': 14, 'no_submission': 1, 'error': 1}
- gpt-5.6-terra|A1: {'wrong_value': 5} · stops {'submitted': 20}

### Items lost and gained (per-task majority)

- gpt-5.6-luna A1→B: +1 gained, −3 lost, 11 both right, 1 both wrong (of 16)
