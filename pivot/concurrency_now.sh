#!/usr/bin/env bash
# Print how many trials may run at once right now (Mason's schedule, Nov 29):
# NIGHT (6) from 23:00 to 08:00 local time (ET), DAY (2) otherwise.
# Override with CONCURRENCY_DAY / CONCURRENCY_NIGHT, or force one value with CONCURRENCY_FIXED.
set -euo pipefail
if [ -n "${CONCURRENCY_FIXED:-}" ]; then echo "$CONCURRENCY_FIXED"; exit 0; fi
HOUR=$((10#$(date +%H)))
if [ "$HOUR" -ge 23 ] || [ "$HOUR" -lt 8 ]; then
  echo "${CONCURRENCY_NIGHT:-6}"
else
  echo "${CONCURRENCY_DAY:-2}"
fi
