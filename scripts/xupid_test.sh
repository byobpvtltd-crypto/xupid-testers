#!/usr/bin/env bash
# On a Mac with the simulator booted: starts Xupid's backend from backend/ (made-up members),
# runs one tester, then counts app crashes, app errors and backend errors.
# Public log: counts and statuses only. Everything readable goes to results/ (encrypted).
set -uo pipefail
ROOT=$PWD; OUT="$ROOT/results/$PERSONA"; mkdir -p "$OUT"
export XUPID_TEST_DATA="$RUNNER_TEMP/xupid-data-$PERSONA"; mkdir -p "$XUPID_TEST_DATA"
SLOG="$ROOT/results/server.log"; WLOG="$ROOT/results/worker.log"
command -v uv >/dev/null || brew install -q uv >/dev/null 2>&1
( cd backend/server && uv sync --frozen --extra dev ) > "$ROOT/results/server-setup.log" 2>&1 || { echo "::error::backend install failed"; exit 1; }
( cd backend/server && XUPID_ENV=dev XUPID_DB="$XUPID_TEST_DATA/xupid.db" UPLOAD_DIR="$XUPID_TEST_DATA/uploads" SMS_BACKEND=console \
    uv run --frozen python "$ROOT/scripts/xupid_seed.py" ) >> "$ROOT/results/server-setup.log" 2>&1
# Eight members, Priya and Rohan with an open chat, Priya not yet asked about AI, invite codes
grep -q '^Created 8 people' "$ROOT/results/server-setup.log" && grep -q '^Test members ready: 1 without a yes to AI, 1 open chats' "$ROOT/results/server-setup.log" \
  || { echo "::error::sample members failed"; exit 1; }
RELAY=""; [ -n "${SCRIPTED:-}" ] && { python3 scripts/xupid_relay.py > /dev/null 2>&1 & RELAY=$!; }
( cd backend/server && exec uv run --frozen python "$ROOT/scripts/xupid_server.py" api ) > "$SLOG" 2>&1 &
API=$!
( cd backend/server && exec uv run --frozen python "$ROOT/scripts/xupid_server.py" worker ) > "$WLOG" 2>&1 &
WORKER=$!
for _ in $(seq 1 60); do curl -fsS -m 3 http://localhost:8000/api/health >/dev/null 2>&1 && break; sleep 1; done
curl -fsS -m 3 http://localhost:8000/api/health >/dev/null || { echo "::error::backend did not start"; exit 1; }
echo "Backend ready"
BEFORE="$RUNNER_TEMP/crash-mark-$PERSONA"; touch "$BEFORE"
# The phone's own log, for the app only
xcrun simctl spawn "$UDID" log stream --level default --style compact --predicate 'process == "Xupid"' > "$RUNNER_TEMP/app.log" 2>/dev/null &
LOGPID=$!
bash scripts/ios/run_agent.sh; CODE=$?
kill "$LOGPID" 2>/dev/null
kill -0 "$API" 2>/dev/null && echo "Backend still running at the end" || echo "::error::backend died during the test"
sleep 5
mkdir -p results/crashes
find "$HOME/Library/Logs/DiagnosticReports" -name 'Xupid*' -newer "$BEFORE" -exec cp {} results/crashes/ \; 2>/dev/null
grep -E 'com\.facebook\.react\.log|\[javascript\]|RCTFatal|Unhandled|ReactNativeJS' "$RUNNER_TEMP/app.log" > results/app-js.log 2>/dev/null
tail -c 3000000 "$RUNNER_TEMP/app.log" > results/app-full.log 2>/dev/null
CRASHES=$(find results/crashes -type f | wc -l | tr -d ' ')
JSERR=$(grep -ciE 'RCTFatal|unhandled|TypeError|ReferenceError' results/app-js.log)
S500=$(grep -cE '"status": ?5[0-9][0-9]|Traceback' "$SLOG")
echo "RESULT $PERSONA: app crashes $CRASHES, app errors $JSERR, backend errors $S500, agent exit $CODE" | tee -a results/counts.txt
# shellcheck disable=SC2086  # RELAY is one word or none
kill "$API" "$WORKER" $RELAY 2>/dev/null; wait "$API" "$WORKER" 2>/dev/null
exit 0
