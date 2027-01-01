#!/usr/bin/env bash
set -euo pipefail

source "$HOME/w4-06-env.sh"
source "$HOME/w4-06-runtime.sh"
cd "$HOME/w4-06-demo"

source <(sed -n '/^set_fault_env() {/,/^}$/p' \
  "$HOME/w4-06-demo-retry.sh")

export RUN_TC12="W305-$(date -u +%Y%m%d%H%M%S)"
mkdir -p "$STATE_DIR"

TC12_STATE="$STATE_DIR/${RUN_TC12}-tc12.json"

printf '%s\n' "$RUN_TC12" > "$HOME/w4-06-tc12-run-id.txt"

SRC_Q_URL="$(aws sqs get-queue-url \
  --queue-name "${PREFIX}-queue" \
  --query QueueUrl --output text)"

DLQ_URL="$(aws sqs get-queue-url \
  --queue-name "${PREFIX}-dlq" \
  --query QueueUrl --output text)"

wait_mapping() {
  for i in $(seq 1 60); do
    STATE="$(aws lambda get-event-source-mapping \
      --uuid "$MAPPING_UUID" \
      --query State --output text)"
    if [[ "$STATE" == "$1" ]]; then
      return 0
    fi
    sleep 3
  done
  return 1
}

echo "=== PARTIAL BATCH FAILURE DEMO ==="
date -u
echo "Account: $ACCOUNT_ID"
echo "Region: $REGION"
echo "Run ID: $RUN_TC12"

# Kiểm tra hai queue đã trống sau TC11
for Q in "$SRC_Q_URL" "$DLQ_URL"; do
  aws sqs get-queue-attributes \
    --queue-url "$Q" \
    --attribute-names \
      ApproximateNumberOfMessages \
      ApproximateNumberOfMessagesNotVisible \
      ApproximateNumberOfMessagesDelayed \
    --output json |
  python3 -c 'import json,sys; a=json.load(sys.stdin)["Attributes"]; print(a); assert all(int(v)==0 for v in a.values()), "Queue not empty"'
done

echo "Preparing mixed batch..."

aws lambda update-event-source-mapping \
  --uuid "$MAPPING_UUID" --no-enabled >/dev/null

wait_mapping Disabled

aws sqs set-queue-attributes \
  --queue-url "$SRC_Q_URL" \
  --attributes VisibilityTimeout=70

aws lambda update-event-source-mapping \
  --uuid "$MAPPING_UUID" \
  --maximum-batching-window-in-seconds 10 >/dev/null

wait_mapping Disabled

set_fault_env persistent "${RUN_TC12}-FAULT"

ARGS=(
  --account "$ACCOUNT_ID"
  --region "$REGION"
  --run-id "$RUN_TC12"
  --git-sha "$GIT_SHA"
  --zip-sha256-base64 "$CONSUMER_SHA"
  --state-file "$TC12_STATE"
)

python3 -u scripts/test_partial_batch_tc12.py \
  "${ARGS[@]}" --phase enqueue

python3 -u scripts/test_partial_batch_tc12.py \
  "${ARGS[@]}" --phase enqueue --apply

echo "Three messages submitted: OK1, FAULT, OK2"

aws lambda update-event-source-mapping \
  --uuid "$MAPPING_UUID" --enabled >/dev/null

wait_mapping Enabled

python3 -u scripts/test_partial_batch_tc12.py \
  "${ARGS[@]}" --phase verify --apply

echo "=== TC12 VERIFICATION PASS ==="
echo "Recovery pending. Preserve evidence first."
date -u
