#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 274.69304380048686, "unit": "degF + phase", "flagged": false}
EOF
