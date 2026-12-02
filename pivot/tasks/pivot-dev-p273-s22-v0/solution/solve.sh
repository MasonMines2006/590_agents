#!/bin/bash
# Oracle: the answer from the IF97 steam tool. The grader uses IAPWS-95, a different formulation.
set -euo pipefail
cat > /app/answer.json <<'EOF'
{"value": 4.685762903122912, "unit": "psia or inches Hg vacuum", "flagged": false}
EOF
