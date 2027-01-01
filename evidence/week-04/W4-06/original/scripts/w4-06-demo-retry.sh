#!/usr/bin/env bash
set -euo pipefail

source "$HOME/w4-06-env.sh"
source "$HOME/w4-06-runtime.sh"
cd "$HOME/w4-06-demo"

set_fault_env() {
  python3 - "$1" "${2:-}" <<'PY'
import json, os, subprocess, sys

mode, target = sys.argv[1], sys.argv[2]
fn = os.environ["PREFIX"] + "-consumer"
region = os.environ["REGION"]

cfg = json.loads(subprocess.check_output([
    "aws", "lambda", "get-function-configuration",
    "--function-name", fn, "--region", region
]))

env = dict(cfg["Environment"]["Variables"])
env["ORDER_TEST_FAULT_MODE"] = mode

if mode == "off":
    env.pop("ORDER_TEST_FAULT_ORDER_ID", None)
else:
    env["ORDER_TEST_FAULT_ORDER_ID"] = target

subprocess.check_call([
    "aws", "lambda", "update-function-configuration",
    "--function-name", fn, "--region", region,
    "--environment", json.dumps({"Variables": env})
], stdout=subprocess.DEVNULL)

subprocess.check_call([
    "aws", "lambda", "wait", "function-updated-v2",
    "--function-name", fn, "--region", region
])

print("Fault mode:", mode)
print("Target:", target or "None")
PY
}

export RUN_TC09="W303-$(date -u +%Y%m%d%H%M%S)"

echo "=== TRANSIENT ERROR AND RETRY DEMO ==="
date -u
echo "Account: $ACCOUNT_ID"
echo "Region: $REGION"
echo "Order ID: ${RUN_TC09}-FAULT"

printf '%s\n' "$RUN_TC09" > "$HOME/w4-06-tc09-run-id.txt"

trap 'set_fault_env off' EXIT

set_fault_env transient "${RUN_TC09}-FAULT"

ARGS=(
  --account "$ACCOUNT_ID"
  --region "$REGION"
  --run-id "$RUN_TC09"
  --git-sha "$GIT_SHA"
  --zip-sha256-base64 "$CONSUMER_SHA"
  --function-response-mode report-batch-item-failures
)

python3 -u scripts/test_retry_tc09.py "${ARGS[@]}"

python3 -u scripts/test_retry_tc09.py "${ARGS[@]}" --apply

set_fault_env off
trap - EXIT

echo "=== DEMO 3 PASS - TC09 ==="
date -u
