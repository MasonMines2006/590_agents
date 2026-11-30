## PIVOT results: dev set (712 trials)

| Model | Arm | n | Accuracy | Wilson 95% CI | pass^k | Tokens/run | Tokens/correct | Agent s/run | Tool calls/run | Stale key |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-5.6-luna | A0 | 53 | 66.0% | 52.6%–77.3% | 45.0% (k=1) | 2,119 | 3,208 | 17.8 | 1.0 | 1 |
| gpt-5.6-luna | A1 | 160 | 70.6% | 63.2%–77.1% | 51.9% (k=2) | 4,232 | 5,993 | 35.9 | 1.8 | 8 |
| gpt-5.6-luna | A2 | 55 | 85.5% | 73.8%–92.4% | 75.0% (k=2) | 14,123 | 16,527 | 20.3 | 5.7 | 0 |
| gpt-5.6-terra | A0 | 55 | 74.5% | 61.7%–84.2% | 55.0% (k=2) | 1,278 | 1,714 | 19.8 | 1.0 | 2 |
| gpt-5.6-terra | A1 | 150 | 78.7% | 71.4%–84.5% | 68.5% (k=1) | 3,031 | 3,853 | 35.3 | 1.6 | 3 |
| gpt-5.6-terra | A2 | 58 | 89.7% | 79.2%–95.2% | 85.0% (k=2) | 11,933 | 13,310 | 17.8 | 5.6 | 0 |
| gpt-5.6-terra | B | 160 | 95.0% | 90.4%–97.4% | 92.6% (k=2) | 5,397 | 5,681 | 15.4 | 3.2 | 3 |

### Error codes (wrong trials only)

- gpt-5.6-luna|A0: {'no_answer': 1, 'wrong_value': 17} · stops {'submitted': 52, 'no_submission': 1}
- gpt-5.6-luna|A1: {'wrong_value': 47} · stops {'submitted': 160}
- gpt-5.6-luna|A2: {'wrong_value': 8} · stops {'submitted': 55}
- gpt-5.6-terra|A0: {'wrong_value': 14} · stops {'submitted': 55}
- gpt-5.6-terra|A1: {'no_answer': 1, 'wrong_value': 31} · stops {'submitted': 149, 'no_submission': 1}
- gpt-5.6-terra|A2: {'wrong_value': 6} · stops {'submitted': 58}
- gpt-5.6-terra|B: {'wrong_value': 8} · stops {'submitted': 160}

### Items lost and gained (per-task majority)

- gpt-5.6-luna A0→A1: +4 gained, −2 lost, 10 both right, 4 both wrong (of 20)
- gpt-5.6-luna A1→A2: +4 gained, −2 lost, 12 both right, 2 both wrong (of 20)
- gpt-5.6-terra A1→B: +9 gained, −2 lost, 42 both right, 1 both wrong (of 54)
- gpt-5.6-terra A0→A1: +2 gained, −2 lost, 12 both right, 4 both wrong (of 20)
- gpt-5.6-terra A1→A2: +4 gained, −0 lost, 14 both right, 2 both wrong (of 20)
- gpt-5.6-terra A2→B: +1 gained, −0 lost, 18 both right, 1 both wrong (of 20)
- gpt-5.6-terra A0→B: +5 gained, −0 lost, 14 both right, 1 both wrong (of 20)
