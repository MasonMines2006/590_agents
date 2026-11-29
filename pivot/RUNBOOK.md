# PIVOT runbook: running the comparison without babysitting it

## What went wrong on Nov 28–29 (dev baseline, arm A1)

- The dev run started at 22:04. From about 23:00, new trials stopped starting:
  `docker compose ... build` hung inside Docker's **BuildKit** builder (`docker buildx ls`
  showed both builders in `error`, "DeadlineExceeded listing workers"). Three builds sat
  for 11 hours. Running containers and the network were fine; only builds hung.
- The Mac also went to idle sleep. Trials that were mid-run lost their API connection
  (`NetworkConnectionError`), and a few hit the 300 s agent timeout while asleep.
- Nothing exited, so nothing woke anyone up. Of about 322 A1 trials, about 70 ended
  in infrastructure exceptions.

## What changed

| Problem | Fix |
|---|---|
| BuildKit deadlock | `run_arms.sh` and `resume_job.sh` export `DOCKER_BUILDKIT=0`, so Compose uses the classic builder (tested: builds while BuildKit was stuck). |
| Idle sleep | Harbor runs under `caffeinate -i`. **This does not prevent sleep when the lid is closed:** keep the lid open and the Mac on power during runs. |
| Silent hangs | `watchdog.sh` now calls `kill_stalled.py` every minute: any `pivot-<set>-*` compose process older than 20 min is killed and logged to `pivot/jobs/STALLS.txt`. Harbor records that trial as an infrastructure error and keeps going. |
| Rate limits | `watchdog.sh` still stops all runs at the first 429/quota error (`pivot/jobs/STOPPED-<set>.txt`). It never retries. |
| Infra failures in the data | `analyze_pivot.py` gives trials with `EnvironmentStartTimeoutError`, `AgentSetupTimeoutError`, `NetworkConnectionError` or `RuntimeError` the code `infra`: counted and reported per cell, left out of accuracy. |
| Rerunning them | `pivot/resume_job.sh <job>` runs `harbor job resume --filter-error-type ...` for those types (copies of the replaced trials go to `pivot/jobs/replaced/`). |

For the Nov 28–29 A1 dev jobs only, `AgentTimeoutError` and `NonZeroAgentExitCodeError`
trials were also rerun (`EXTRA_ERRORS=...`), because they happened while the machine
slept. In a healthy run those are model failures and are **not** rerun.

## Image builds

Each trial builds its task image (`python:3.12-slim` + `pytest`) under a trial-unique
Compose project name, so Harbor can't reuse one prebuilt image without editing the
frozen tasks. With layer caching the build takes seconds; the hang was BuildKit, not
the build itself. Pre-pulling the base image (`docker pull python:3.12-slim-bookworm`)
is the one cheap step that helps.

## Order of operations

```bash
make pivot-dev          # dev, both models, all arms (+ watchdog), then metrics + estimate
git tag pivot-final-v1  # freeze: run_arms.sh refuses the final set without a clean tag
make pivot-final        # held-out 20-task subset, 5 trials (+ watchdog), metrics, site/deck
pivot/resume_job.sh pivot/jobs/<job>   # only if a job has infra errors
```
