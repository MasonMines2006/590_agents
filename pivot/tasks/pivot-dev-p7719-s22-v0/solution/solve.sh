#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 32738.9114782156, "unit": "lbm/hr", "flagged": false}
EOF
