#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 1133.0527534734997, "unit": "Btu/lbm", "flagged": false}
EOF
