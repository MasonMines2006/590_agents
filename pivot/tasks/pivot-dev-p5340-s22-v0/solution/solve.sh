#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 96.84755647024316, "unit": "percent quality (or 'superheated')", "flagged": false}
EOF
