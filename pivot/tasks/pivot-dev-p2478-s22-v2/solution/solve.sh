#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 301.7721843720366, "unit": "Btu/lbm + percent moisture", "flagged": false}
EOF
