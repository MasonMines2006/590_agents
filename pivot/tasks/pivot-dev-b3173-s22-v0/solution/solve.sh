#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 29.097725296542485, "unit": "feet (level) or psid (D/P)", "flagged": false}
EOF
