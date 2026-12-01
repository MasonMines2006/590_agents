## PIVOT results: final set (483 trials)

| Model | Arm | n | Accuracy | Wilson 95% CI | pass^k | Tokens/run | Tokens/correct | Agent s/run | Tool calls/run | Stale key |
|---|---|---|---|---|---|---|---|---|---|---|
| gpt-5.6-luna | A0 | 60 | 68.3% | 55.8%–78.7% | 55.0% (k=3) | 1,750 | 2,561 | 15.9 | 1.0 | 1 |
| gpt-5.6-luna | A1 | 60 | 70.0% | 57.5%–80.1% | 60.0% (k=3) | 3,460 | 4,942 | 22.6 | 1.5 | 0 |
| gpt-5.6-luna | A2 | 60 | 81.7% | 70.1%–89.4% | 65.0% (k=3) | 13,736 | 16,820 | 16.6 | 6.0 | 0 |
| gpt-5.6-luna | B | 60 | 90.0% | 79.9%–95.3% | 85.0% (k=3) | 6,068 | 6,742 | 21.1 | 3.3 | 0 |
| gpt-5.6-terra | A0 | 60 | 73.3% | 61.0%–82.9% | 55.0% (k=3) | 1,212 | 1,653 | 14.2 | 1.0 | 1 |
| gpt-5.6-terra | A1 | 60 | 73.3% | 61.0%–82.9% | 55.0% (k=3) | 2,202 | 3,003 | 19.0 | 1.4 | 1 |
| gpt-5.6-terra | A2 | 60 | 86.7% | 75.8%–93.1% | 75.0% (k=3) | 10,581 | 12,209 | 15.8 | 5.4 | 0 |
| gpt-5.6-terra | B | 60 | 91.7% | 81.9%–96.4% | 85.0% (k=3) | 5,137 | 5,604 | 15.9 | 3.1 | 0 |

### Error codes (wrong trials only)

- gpt-5.6-luna|A0: {'timeout_or_crash': 2, 'wrong_value': 17} · stops {'submitted': 58, 'error': 2}
- gpt-5.6-luna|A1: {'timeout_or_crash': 3, 'wrong_value': 15} · stops {'submitted': 57, 'error': 3}
- gpt-5.6-luna|A2: {'wrong_value': 11} · stops {'submitted': 60}
- gpt-5.6-luna|B: {'no_answer': 2, 'wrong_value': 4} · stops {'submitted': 58, 'no_submission': 2}
- gpt-5.6-terra|A0: {'timeout_or_crash': 1, 'wrong_value': 15} · stops {'submitted': 59, 'error': 1}
- gpt-5.6-terra|A1: {'wrong_value': 16} · stops {'submitted': 60}
- gpt-5.6-terra|A2: {'wrong_value': 8} · stops {'submitted': 60}
- gpt-5.6-terra|B: {'wrong_value': 5} · stops {'submitted': 60}

### Items lost and gained (per-task majority)

- gpt-5.6-luna A1→B: +5 gained, −1 lost, 13 both right, 1 both wrong (of 20)
- gpt-5.6-luna A0→A1: +1 gained, −0 lost, 13 both right, 6 both wrong (of 20)
- gpt-5.6-luna A1→A2: +5 gained, −2 lost, 12 both right, 1 both wrong (of 20)
- gpt-5.6-luna A2→B: +2 gained, −1 lost, 16 both right, 1 both wrong (of 20)
- gpt-5.6-luna A0→B: +5 gained, −0 lost, 13 both right, 2 both wrong (of 20)
- gpt-5.6-terra A1→B: +4 gained, −0 lost, 15 both right, 1 both wrong (of 20)
- gpt-5.6-terra A0→A1: +4 gained, −3 lost, 11 both right, 2 both wrong (of 20)
- gpt-5.6-terra A1→A2: +4 gained, −1 lost, 14 both right, 1 both wrong (of 20)
- gpt-5.6-terra A2→B: +1 gained, −0 lost, 18 both right, 1 both wrong (of 20)
- gpt-5.6-terra A0→B: +5 gained, −0 lost, 14 both right, 1 both wrong (of 20)
