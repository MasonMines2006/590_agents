## PIVOT results: dev set (1001 trials)

| Model | Arm | n | Accuracy | Wilson 95% CI | pass^k | Tokens/run | Tokens/correct | Agent s/run | Tool calls/run | Stale key |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-5.6-luna | A0 | 60 | 66.7% | 54.1%–77.3% | 45.0% (k=3) | 2,164 | 3,245 | 18.5 | 1.0 | 1 |
| gpt-5.6-luna | A1 | 162 | 69.8% | 62.3%–76.3% | 51.9% (k=3) | 4,214 | 6,042 | 36.1 | 1.8 | 8 |
| gpt-5.6-luna | A2 | 60 | 81.7% | 70.1%–89.4% | 65.0% (k=3) | 14,927 | 18,277 | 22.6 | 5.9 | 0 |
| gpt-5.6-luna | B | 162 | 87.0% | 81.0%–91.4% | 74.1% (k=3) | 6,001 | 6,895 | 25.1 | 3.2 | 3 |
| gpt-5.6-terra | A0 | 60 | 71.7% | 59.2%–81.5% | 55.0% (k=3) | 1,244 | 1,736 | 20.3 | 1.0 | 2 |
| gpt-5.6-terra | A1 | 162 | 75.9% | 68.8%–81.9% | 61.1% (k=3) | 2,644 | 3,482 | 34.8 | 1.4 | 3 |
| gpt-5.6-terra | A2 | 60 | 86.7% | 75.8%–93.1% | 75.0% (k=3) | 11,903 | 13,734 | 18.6 | 5.5 | 0 |
| gpt-5.6-terra | B | 162 | 95.1% | 90.6%–97.5% | 92.6% (k=3) | 5,387 | 5,667 | 15.4 | 3.2 | 3 |

### Error codes (wrong trials only)

- gpt-5.6-luna|A0: {'no_answer': 1, 'timeout_or_crash': 1, 'wrong_value': 18} · stops {'submitted': 58, 'no_submission': 1, 'error': 1}
- gpt-5.6-luna|A1: {'timeout_or_crash': 2, 'wrong_value': 47} · stops {'submitted': 160, 'error': 2}
- gpt-5.6-luna|A2: {'timeout_or_crash': 3, 'wrong_value': 8} · stops {'submitted': 57, 'error': 3}
- gpt-5.6-luna|B: {'no_answer': 13, 'wrong_value': 8} · stops {'submitted': 149, 'no_submission': 12, 'time_limit': 1}
- gpt-5.6-terra|A0: {'timeout_or_crash': 2, 'wrong_value': 15} · stops {'submitted': 58, 'error': 2}
- gpt-5.6-terra|A1: {'no_answer': 1, 'timeout_or_crash': 7, 'wrong_value': 31} · stops {'submitted': 154, 'no_submission': 1, 'error': 7}
- gpt-5.6-terra|A2: {'timeout_or_crash': 2, 'wrong_value': 6} · stops {'submitted': 58, 'error': 2}
- gpt-5.6-terra|B: {'wrong_value': 8} · stops {'submitted': 162}

### Items lost and gained (per-task majority)

- gpt-5.6-luna A1→B: +13 gained, −2 lost, 37 both right, 2 both wrong (of 54)
- gpt-5.6-luna A0→A1: +2 gained, −2 lost, 12 both right, 4 both wrong (of 20)
- gpt-5.6-luna A1→A2: +5 gained, −2 lost, 12 both right, 1 both wrong (of 20)
- gpt-5.6-luna A2→B: +2 gained, −0 lost, 17 both right, 1 both wrong (of 20)
- gpt-5.6-luna A0→B: +5 gained, −0 lost, 14 both right, 1 both wrong (of 20)
- gpt-5.6-terra A1→B: +11 gained, −2 lost, 40 both right, 1 both wrong (of 54)
- gpt-5.6-terra A0→A1: +1 gained, −2 lost, 13 both right, 4 both wrong (of 20)
- gpt-5.6-terra A1→A2: +4 gained, −0 lost, 14 both right, 2 both wrong (of 20)
- gpt-5.6-terra A2→B: +1 gained, −0 lost, 18 both right, 1 both wrong (of 20)
- gpt-5.6-terra A0→B: +4 gained, −0 lost, 15 both right, 1 both wrong (of 20)
