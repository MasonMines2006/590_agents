#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 71305.12546311594, "unit": "Btu", "flagged": false}
EOF
