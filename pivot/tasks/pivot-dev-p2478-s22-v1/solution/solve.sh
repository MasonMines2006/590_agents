#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 359.39689908976493, "unit": "Btu/lbm + percent moisture", "flagged": false}
EOF
