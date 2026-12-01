"""Save the Mac's sleep intervals, so the analysis can tell sleep from agent failures.

    python3 pivot/sleep_log.py      # merges into pivot/results/sleep_intervals.json

macOS keeps about a week of `pmset -g log`, so the intervals are saved with the results.
An interval runs from a Sleep entry to the next Wake or DarkWake entry.
"""

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

OUT = Path(__file__).resolve().parent / "results" / "sleep_intervals.json"
LINE = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [-+]\d{4}) (Sleep|Wake|DarkWake)\s+\t?(.*)")


def parse(log: str) -> list[tuple[str, str]]:
    intervals: list[tuple[str, str]] = []
    start: datetime | None = None
    for line in log.splitlines():
        match = LINE.match(line)
        if match is None or match.group(3).startswith("Requests"):
            continue
        when = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S %z")
        if match.group(2) == "Sleep":
            start = start or when
        elif start is not None:
            intervals.append((start.isoformat(), when.isoformat()))
            start = None
    return intervals


def main() -> None:
    log = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True, check=True).stdout
    saved = json.loads(OUT.read_text()) if OUT.is_file() else []
    merged = sorted({tuple(pair) for pair in saved} | set(parse(log)))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(merged, indent=0) + "\n")
    print(f"{len(merged)} sleep intervals saved")


if __name__ == "__main__":
    main()
