# PIVOT evaluation tasks

The 74 Harbor tasks behind every reported result, copied unchanged from the frozen export
(`nureth22-gfe-variants`, branch `feat/steam-bank`, commit `190e2ef`, `exports/harbor/`):

| Set | Tasks | Used for |
|---|---|---|
| `pivot-dev-*` | 54 | development runs (`pivot/results/dev_*`); `pivot/dev_subset.txt` lists the 20 that A0 and A2 ran |
| `pivot-final-*` | 20 | the held-out run (`pivot/results/final_*`), chosen by `pivot/final_subset.txt` (seed 590, one per template) |

Each task folder is a standard Harbor task:

```
<task>/
  task.toml            metadata (template, parent NRC question, seed) and timeouts
  instruction.md       the question the agent sees
  environment/         Dockerfile for the task container (python:3.12-slim + pytest)
  tests/               the scoring method: expected.json (IAPWS-95 key, 1% tolerance,
                       absolute floor), harbor_check.py (standard library only),
                       test_outputs.py and test.sh (write reward 1 or 0)
  solution/            the oracle answer (scores 1); doing nothing scores 0
```

**Scoring.** The agent writes `/app/answer.json` (`{"value", "unit", "flagged"}`) through its
`submit_answer` tool. `harbor_check.is_close` accepts a value within `rel_tol` of the key or within
`abs_tol_floor`, whichever is looser. There is no LLM judge.

**Checked on 2026-12-02:** re-grading every recorded trial with these copied keys and grader
reproduces the recorded reward for all 472 graded held-out trials and all 858 graded dev
trials. The one other dev row is a cancelled trial that was never graded and is counted as an
infrastructure error.

**Run against these copies** (no sibling checkout of the generator needed):

```bash
TASKS_DIR="$PWD/pivot/tasks" TRIALS=3 pivot/run_matrix.sh dev gpt-5.6-luna pivot_a0 pivot_a1 pivot_a2 pivot_b
```

The generator that made these variants (templates, physics oracle, export code) lives in the
separate `nureth22-gfe-variants` repository, which is also the basis of a NURETH-22 paper.
