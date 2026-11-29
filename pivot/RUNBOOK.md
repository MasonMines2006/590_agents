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

## Concurrency (changed mid-dev, Nov 29 ~11:15)

- Nov 28 22:04 → Nov 29 ~11:15: two streams (luna, terra) of 6 trials each, 12 at once.
- From Nov 29 ~11:15: **2 trials at a time in total**, one job after another
  (`pivot/run_queue.sh`, `CONCURRENCY=2`), because the laptop was overloaded.
- Concurrency changes only wall time, never the prompt, tools, budget or model, so
  accuracy and token counts are comparable across the change. **Time is not**: agent
  seconds per run include API latency and CPU contention, so the analysis reports
  time per concurrency setting (`concurrency` column in `*_trials.csv`).
- Interrupted trials (`CancelledError`) were rerun with `harbor job resume`.
- To save time at 2-at-a-time, dev arms A0 and A2 ran on the stratified 20-task
  `pivot/dev_subset.txt` (A1 and B ran on all 54 dev tasks).

## Concurrency schedule (from Nov 29, approved by Mason)

- **6 trials at once from 23:00 to 08:00 ET, 2 otherwise** (`pivot/concurrency_now.sh`).
- `pivot/run_plan.sh` runs each cell (model × arm) in chunks of up to 10 tasks, one
  Harbor job per chunk, reading the schedule before each chunk. The switch happens
  within one chunk (about 10–25 min) of 23:00 and 08:00; no running job is touched.
- It never uses `harbor job resume`: it counts the scored trials each task already
  has across every job of the cell and starts a new job for what's missing.
- Each trial's concurrency is its job's `n_concurrent_trials` (12 for trials started
  before the 11:10 throttle), and `analyze_pivot.py` reports agent seconds per level.

## Disk space

Harbor deletes each trial's container (`environment.delete = true`) but keeps the image
it built (`pivot-<set>-<task>__<id>__env-main`). `pivot/prune_images.sh` removes only
images named `pivot-*`, with plain `docker rmi` (no `-f`), so images that running trials
use are skipped and other projects' images (`cora-*`, `postgres`, …) are never listed.
The watchdog runs it every 10 minutes. These images share almost every layer with
`python:3.12-slim`, so each one costs only a few MB: the first cleanup (Nov 29) removed
20 images and freed about 30 MB. PIVOT leaves no volumes. Docker's other ~13 GB of
images belongs to other projects.

## Image builds

Each trial builds its task image (`python:3.12-slim` + `pytest`) under a trial-unique
Compose project name, so Harbor can't reuse one prebuilt image without editing the
frozen tasks. With layer caching the build takes seconds; the hang was BuildKit, not
the build itself. Pre-pulling the base image (`docker pull python:3.12-slim-bookworm`)
is the one cheap step that helps.

## Order of operations

```bash
make pivot-dev          # dev queue, one job at a time, 2 trials at once (+ watchdog), then metrics + estimate
git tag pivot-final-v1  # freeze: run_arms.sh refuses the final set without a clean tag
make pivot-final        # held-out 20-task subset, 5 trials, one job at a time (+ watchdog), metrics, site/deck
pivot/resume_job.sh pivot/jobs/<job>   # only if a job has infra errors
```
