# Why wrong answers were wrong (exploratory; code + Jev)

331 `wrong_value` runs. Columns are arms; cells are run counts.

| Cause | A0 | A1 | A1v2 | A2 | B | Bp | Bv2 | Total |
|---|---|---|---|---|---|---|---|---|
| imprecise_property_values | 0 | 6 | 2 | 0 | 0 | 0 | 0 | 8 |
| misread_question | 0 | 1 | 0 | 4 | 0 | 0 | 0 | 5 |
| no_visible_work | 75 | 57 | 11 | 18 | 17 | 4 | 5 | 187 |
| rounded_too_coarsely | 24 | 10 | 11 | 10 | 6 | 3 | 2 | 66 |
| stale_key | 4 | 3 | 0 | 1 | 1 | 0 | 0 | 9 |
| unclear | 0 | 16 | 6 | 17 | 3 | 2 | 2 | 46 |
| unstated_assumption | 0 | 5 | 2 | 3 | 0 | 0 | 0 | 10 |

## Check against code-known property sources

Jev's `property_source` matches the known source on 30 of 31 runs (97%).

Hand-label `jev_label_sample.csv` (column `mason_cause`) for the real accuracy check.
