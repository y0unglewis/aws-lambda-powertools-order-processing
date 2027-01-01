#!/usr/bin/env bash
set -euo pipefail

source "$HOME/w4-06-env.sh"
source "$HOME/w4-06-runtime.sh"
cd "$HOME/w4-06-demo"

# Tái sử dụng hàm cấu hình fault từ cảnh 5
source <(sed -n '/^set_fault_env() {/,/^}$/p' \
  "$HOME/w4-06-demo-retry.sh")

export RUN_TC10="W304-$(date -u +%Y%m%d%H%M%S)"

printf '%s\n' "$RUN_TC10" > "$HOME/w4-06-tc10-run-id.txt"

echo "=== PERSISTENT ERROR AND DLQ DEMO ==="
date -u
echo "Account: $ACCOUNT_ID"
echo "Region: $REGION"
echo "Order ID: ${RUN_TC10}-FAULT"

trap 'set_fault_env off' EXIT

set_fault_env persistent "${RUN_TC10}-FAULT"

ARGS=(
  --phase tc10
  --account "$ACCOUNT_ID"
  --region "$REGION"
  --run-id "$RUN_TC10"
  --git-sha "$GIT_SHA"
  --zip-sha256-base64 "$CONSUMER_SHA"
  --function-response-mode report-batch-item-failures
)

python3 -u scripts/test_dlq_tc10_tc11.py "${ARGS[@]}"

python3 -u scripts/test_dlq_tc10_tc11.py "${ARGS[@]}" --apply

set_fault_env off
trap - EXIT

echo "=== TC10 PASS ==="
echo "Message retained in DLQ for demonstration."
date -u
