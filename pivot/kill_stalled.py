"""Kill PIVOT `docker compose` processes that have been stuck for too long.

    python3 pivot/kill_stalled.py <dev|final> [--minutes 20] [--log pivot/jobs/STALLS.txt]

Called every minute by watchdog.sh. A healthy compose step (build, up, exec, down)
takes seconds; an agent run is capped at 300 s. So a compose process for a
`pivot-<set>-*` project that is older than --minutes is stuck (on Nov 28-29 three
`docker compose build` calls hung for 11 hours after BuildKit deadlocked).

Killing it makes Harbor record that trial as an infrastructure error (for example
EnvironmentStartTimeoutError), not a model failure, and move on. pivot/resume_job.sh
reruns such trials later. Every kill is appended to the log.
"""

import argparse
import json
import os
import re
import signal
import subprocess
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def elapsed_seconds(etime: str) -> int:
    """Parse ps's elapsed time, [[dd-]hh:]mm:ss, into seconds."""
    days = 0
    if "-" in etime:
        day_text, etime = etime.split("-", 1)
        days = int(day_text)
    parts = [int(p) for p in etime.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    hours, minutes, seconds = parts
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def stuck_processes(set_name: str, limit_seconds: int) -> list[tuple[int, int, str]]:
    """(pid, age in seconds, project) for compose processes of this set older than the limit."""
    listing = subprocess.run(
        ["ps", "-axo", "pid=,etime=,command="], capture_output=True, text=True, check=True
    ).stdout
    found: list[tuple[int, int, str]] = []
    for line in listing.splitlines():
        match = re.match(r"\s*(\d+)\s+(\S+)\s+(.*)", line)
        if match is None:
            continue
        pid, etime, command = int(match.group(1)), match.group(2), match.group(3)
        project = re.search(rf"--project-name (pivot-{set_name}-\S+)", command)
        if "docker compose" not in command or project is None:
            continue
        age = elapsed_seconds(etime)
        if age > limit_seconds:
            found.append((pid, age, project.group(1)))
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("set", choices=["dev", "final"])
    parser.add_argument("--minutes", type=int, default=20)
    parser.add_argument("--log", type=Path, default=REPO / "pivot" / "jobs" / "STALLS.txt")
    args = parser.parse_args()
    # Wall-clock age includes sleep, and killing a trial just because the Mac slept loses
    # it. Count the once-a-minute checks (awake minutes) each old process was seen in.
    state = args.log.with_name(f"stall-counts-{args.set}.json")
    old = json.loads(state.read_text()) if state.is_file() else {}
    stuck = stuck_processes(args.set, 60)
    counts = {str(pid): old.get(str(pid), 0) + 1 for pid, _age, _project in stuck}
    state.write_text(json.dumps(counts))
    for pid, age, project in stuck:
        if counts[str(pid)] < args.minutes:
            continue
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
        when = datetime.now().isoformat(timespec="seconds")
        line = f"{when} killed pid {pid} ({project}) stuck {age // 60} min"
        args.log.parent.mkdir(parents=True, exist_ok=True)
        with args.log.open("a") as log:
            log.write(line + "\n")
        print(line)


if __name__ == "__main__":
    main()
