#!/usr/bin/env bash
# One group of made-up people using the app on this machine's own private server.
# Public log: counts only. Everything readable goes to results/ (encrypted).
set -uo pipefail
ROOT=$PWD; mkdir -p results
export XUPID_TEST_DATA="$RUNNER_TEMP/data" SCRIPTED=1 RELAY_MATCH=1; mkdir -p "$XUPID_TEST_DATA/uploads"
[ $((SHARD % 2)) = 1 ] && export COACH_OFF=1   # half the groups as on the live server
# Everyone here shares one address, which real people don't, so the per-address limits are raised.
export RATE_LIMIT_SIGNUP_MAX=1000 RATE_LIMIT_CHAT_MINUTE_MAX=60 RATE_LIMIT_PHONE_SEND_IP_MAX=1000 RATE_LIMIT_PHONE_SEND_ALL_MAX=1000 \
  RATE_LIMIT_PHONE_SEND_ALL_DAY_MAX=5000 MATCH_AUTO_INTERVAL_SECONDS=20 MATCH_MANUAL_INTERVAL_SECONDS=10
( cd backend/server && uv sync --frozen --extra dev ) > results/setup.log 2>&1 || { echo "::error::backend install failed"; exit 1; }
( cd backend/server && XUPID_ENV=dev XUPID_DB="$XUPID_TEST_DATA/xupid.db" UPLOAD_DIR="$XUPID_TEST_DATA/uploads" SMS_BACKEND=console \
    uv run --frozen python "$ROOT/scripts/crowd/invites.py" "$PEOPLE" ) >> results/setup.log 2>&1 || { echo "::error::invites failed"; exit 1; }
python3 scripts/xupid_relay.py > /dev/null 2>&1 &
python3 scripts/crowd/web.py "$ROOT/web" > /dev/null 2>&1 &
( cd backend/server && exec uv run --frozen python "$ROOT/scripts/xupid_server.py" api ) > results/server.log 2>&1 &
API=$!
( cd backend/server && exec uv run --frozen python "$ROOT/scripts/xupid_server.py" worker ) > results/worker.log 2>&1 &
for _ in $(seq 1 60); do curl -fsS -m 3 http://localhost:8000/api/health >/dev/null 2>&1 && break; sleep 1; done
curl -fsS -m 3 http://localhost:8000/api/health >/dev/null || { echo "::error::backend did not start"; exit 1; }
python3 scripts/crowd/use_app.py "$SHARD" "$PEOPLE" "$ROOT/backend/client/public/taste" results 2> results/tester-errors.log | grep '^RESULT' || echo "::error::testers stopped early"
kill -0 "$API" 2>/dev/null && echo "Backend still running at the end" || echo "::error::backend died"
echo "Backend errors: $(cat results/server.log results/worker.log | grep -cE '"status": ?5[0-9][0-9]|Traceback')"
exit 0
