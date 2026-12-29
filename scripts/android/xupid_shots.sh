#!/usr/bin/env bash
# With an emulator up: Xupid's backend with the store's sample members, then the walk.
set -uo pipefail
ROOT=$PWD; mkdir -p results/android
export XUPID_TEST_DATA="$RUNNER_TEMP/xupid-data" SCRIPTED=1 ONLY=store; mkdir -p "$XUPID_TEST_DATA"
( cd src/server && XUPID_ENV=dev XUPID_DB="$XUPID_TEST_DATA/xupid.db" UPLOAD_DIR="$XUPID_TEST_DATA/uploads" SMS_BACKEND=console \
    uv run --frozen python "$ROOT/scripts/xupid_seed.py" ) >> results/server-setup.log 2>&1
grep -q "^Dressed for the store" results/server-setup.log || { echo "::error::sample members failed"; exit 1; }
python3 scripts/xupid_relay.py >/dev/null 2>&1 &
( cd src/server && exec uv run --frozen python "$ROOT/scripts/xupid_server.py" api ) > results/server.log 2>&1 &
for _ in $(seq 1 60); do curl -fsS -m 3 http://localhost:8000/api/health >/dev/null 2>&1 && break; sleep 1; done
curl -fsS -m 3 http://localhost:8000/api/health >/dev/null || { echo "::error::backend did not start"; exit 1; }
adb reverse tcp:8000 tcp:8000
adb shell settings put global sysui_demo_allowed 1
D="adb shell am broadcast -a com.android.systemui.demo -e command"
$D enter >/dev/null; $D clock -e hhmm 0941 >/dev/null; $D notifications -e visible false >/dev/null
$D battery -e level 100 -e plugged false >/dev/null; $D network -e wifi show -e level 4 -e fully true >/dev/null
adb emu geo fix 73.8567 18.5204 >/dev/null
# the emulator's own setup program can hang, and its pop-up then covers the app
adb shell pm disable-user --user 0 com.google.android.googlesdksetup >/dev/null 2>&1; sleep 3
adb install -g results/xupid-test.apk >/dev/null 2>&1 && adb shell pm reset-permissions >/dev/null 2>&1
adb shell am start -W -a android.intent.action.MAIN -c android.intent.category.HOME >/dev/null 2>&1; adb logcat -c
python3 scripts/android/xupid_walk.py results/android
