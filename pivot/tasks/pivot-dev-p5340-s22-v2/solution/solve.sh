#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 96.85631035935555, "unit": "percent quality (or 'superheated')", "flagged": false}
EOF
