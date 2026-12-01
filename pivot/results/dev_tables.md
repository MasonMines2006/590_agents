## PIVOT results: dev set (918 trials)

| Model | Arm | n | Accuracy | Wilson 95% CI | pass^k | Tokens/run | Tokens/correct | Agent s/run | Tool calls/run | Stale key |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-5.6-luna | A0 | 54 | 64.8% | 51.5%–76.2% | 45.0% (k=2) | 2,079 | 3,208 | 18.2 | 1.0 | 1 |
| gpt-5.6-luna | A1 | 162 | 69.8% | 62.3%–76.3% | 51.9% (k=3) | 4,214 | 6,042 | 36.1 | 1.8 | 8 |
| gpt-5.6-luna | A2 | 58 | 81.0% | 69.1%–89.1% | 65.0% (k=2) | 14,204 | 17,529 | 22.1 | 5.7 | 0 |
| gpt-5.6-luna | B | 101 | 90.1% | 82.7%–94.5% | 88.2% (k=1) | 5,458 | 6,058 | 27.7 | 3.0 | 3 |
| gpt-5.6-terra | A0 | 57 | 71.9% | 59.2%–81.9% | 55.0% (k=2) | 1,233 | 1,714 | 20.4 | 1.0 | 2 |
| gpt-5.6-terra | A1 | 153 | 74.5% | 67.1%–80.8% | 61.1% (k=2) | 2,684 | 3,602 | 36.1 | 1.4 | 3 |
| gpt-5.6-terra | A2 | 60 | 86.7% | 75.8%–93.1% | 75.0% (k=3) | 11,903 | 13,734 | 18.6 | 5.5 | 0 |
| gpt-5.6-terra | B | 160 | 95.0% | 90.4%–97.4% | 92.6% (k=2) | 5,397 | 5,681 | 15.4 | 3.2 | 3 |

### Error codes (wrong trials only)

- gpt-5.6-luna|A0: {'no_answer': 1, 'timeout_or_crash': 1, 'wrong_value': 17} · stops {'submitted': 52, 'no_submission': 1, 'error': 1}
- gpt-5.6-luna|A1: {'timeout_or_crash': 2, 'wrong_value': 47} · stops {'submitted': 160, 'error': 2}
- gpt-5.6-luna|A2: {'timeout_or_crash': 3, 'wrong_value': 8} · stops {'submitted': 55, 'error': 3}
- gpt-5.6-luna|B: {'no_answer': 3, 'wrong_value': 7} · stops {'submitted': 98, 'no_submission': 2, 'time_limit': 1}
- gpt-5.6-terra|A0: {'timeout_or_crash': 2, 'wrong_value': 14} · stops {'submitted': 55, 'error': 2}
- gpt-5.6-terra|A1: {'no_answer': 1, 'timeout_or_crash': 7, 'wrong_value': 31} · stops {'submitted': 145, 'no_submission': 1, 'error': 7}
- gpt-5.6-terra|A2: {'timeout_or_crash': 2, 'wrong_value': 6} · stops {'submitted': 58, 'error': 2}
- gpt-5.6-terra|B: {'wrong_value': 8} · stops {'submitted': 160}

### Items lost and gained (per-task majority)

- gpt-5.6-luna A1→B: +11 gained, −4 lost, 34 both right, 2 both wrong (of 51)
- gpt-5.6-luna A0→A1: +4 gained, −2 lost, 10 both right, 4 both wrong (of 20)
- gpt-5.6-luna A1→A2: +4 gained, −2 lost, 12 both right, 2 both wrong (of 20)
- gpt-5.6-luna A2→B: +3 gained, −2 lost, 13 both right, 1 both wrong (of 19)
- gpt-5.6-luna A0→B: +6 gained, −2 lost, 10 both right, 1 both wrong (of 19)
- gpt-5.6-terra A1→B: +11 gained, −2 lost, 40 both right, 1 both wrong (of 54)
- gpt-5.6-terra A0→A1: +2 gained, −2 lost, 12 both right, 4 both wrong (of 20)
- gpt-5.6-terra A1→A2: +4 gained, −0 lost, 14 both right, 2 both wrong (of 20)
- gpt-5.6-terra A2→B: +1 gained, −0 lost, 18 both right, 1 both wrong (of 20)
- gpt-5.6-terra A0→B: +5 gained, −0 lost, 14 both right, 1 both wrong (of 20)
