#!/usr/bin/env bash
set -euo pipefail

source "$HOME/w4-06-env.sh"
source "$HOME/w4-06-runtime.sh"

cd "$HOME/w4-06-demo"

source <(sed -n '/^set_fault_env() {/,/^}$/p' \
  "$HOME/w4-06-demo-retry.sh")

export RUN_TC14="W307-$(date -u +%Y%m%d%H%M%S)"

mkdir -p "$STATE_DIR"

printf '%s\n' "$RUN_TC14" \
  > "$HOME/w4-06-tc14-run-id.txt"

echo "=== CLOUDWATCH MONITORING DEMO ==="
date -u
echo "Account: $ACCOUNT_ID"
echo "Region: $REGION"
echo "Run ID: $RUN_TC14"

ARGS=(
  --account "$ACCOUNT_ID"
  --region "$REGION"
  --run-id "$RUN_TC14"
  --git-sha "$GIT_SHA"
  --zip-sha256-base64 "$CONSUMER_SHA"
  --state-dir "$STATE_DIR"
)

trap 'set_fault_env off' EXIT

echo "=== STEP 1: PREFLIGHT ==="

python3 -u scripts/test_metrics_tc14.py \
  "${ARGS[@]}" \
  --zip "$ARTIFACTS_DIR/improved-consumer.zip" \
  --phase preflight

echo "=== STEP 2: GENERATE TEST WORKLOAD ==="

python3 -u scripts/test_metrics_tc14.py \
  "${ARGS[@]}" \
  --phase run --apply

echo "=== STEP 3: VERIFY METRICS ==="

python3 -u scripts/test_metrics_tc14.py \
  "${ARGS[@]}" \
  --phase verify

set_fault_env off
trap - EXIT

echo "=== STEP 4: VERIFY DASHBOARD AND ALARMS ==="

python3 -u scripts/manage_cloudwatch_monitoring.py \
  --phase verify \
  --account "$ACCOUNT_ID" \
  --region "$REGION" \
  --git-sha "$GIT_SHA" \
  --lookback-hours 2

date -u
echo "=== DEMO 6 PASS - TC14 ==="
