#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 17.695948775513447, "unit": "psi (gauge or absolute, as the question asks)", "flagged": false}
EOF
