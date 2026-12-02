#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 14.305553733414076, "unit": "feet (level) or psid (D/P)", "flagged": false}
EOF
