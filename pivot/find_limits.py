"""Exit 1 (and write pivot/jobs/STOPPED-<set>.txt) if any trial hit a 429 or quota error.

    python3 pivot/find_limits.py <dev|final>

Reads Harbor's exception messages AND the agent logs: the adapter writes stderr.txt only
when the agent exits normally, so a crashed (429) trial is visible only in result.json.
"""

import glob
import json
import re
import sys
from pathlib import Path

JOBS = Path(__file__).resolve().parent / "jobs"
PATTERN = re.compile(
    r"RateLimit|Error code: 429|insufficient_quota|exceeded your current quota|Too Many Requests"
)


def main() -> None:
    set_name = sys.argv[1]
    for path in glob.glob(f"{JOBS}/{set_name}-*/*/result.json"):
        error = json.loads(Path(path).read_text()).get("exception_info") or {}
        log = Path(path).parent / "agent" / "stderr.txt"
        text = f"{error.get('exception_type')} {error.get('exception_message')}"
        if log.is_file():
            text += log.read_text(errors="replace")
        match = PATTERN.search(text)
        if match:
            (JOBS / f"STOPPED-{set_name}.txt").write_text(f"{path}\n{match.group(0)}\n")
            print(f"rate limit or quota: {match.group(0)} in {path}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
