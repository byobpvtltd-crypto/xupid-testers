#!/usr/bin/env bash
# One persona of ROWS after the other: a fresh simulator, a fresh backend, one tester.
# Each persona's files end up in results/<persona>-run/
set -uo pipefail
N=$(python3 -c 'import json,os;print(len(json.loads(os.environ["ROWS"])))')
mkdir -p finished; mv results/build-ios.log finished/ 2>/dev/null
for i in $(seq 0 $((N - 1))); do
  eval "$(I=$i python3 -c '
import json, os, shlex
r = json.loads(os.environ["ROWS"])[int(os.environ["I"])]
for k, v in (("PERSONA", "persona"), ("SIMULATOR", "simulator"), ("IOS_MAJOR", "ios"), ("TEXT_SIZE", "text_size"),
             ("THEME", "theme"), ("LOCALE", "locale"), ("GEO", "geo"), ("INCREASE_CONTRAST", "increase_contrast"),
             ("REDUCE_MOTION", "reduce_motion"), ("COLOR_FILTER", "color_filter")):
    print(f"export {k}={shlex.quote(str(r[v]))}")')"
  # the fixed walk reads and types English: Xupid is for India
  [ -n "${SCRIPTED:-}" ] && export LOCALE=en-IN
  echo "== $PERSONA"
  rm -rf results; mkdir -p results; ENVF="$RUNNER_TEMP/env-$PERSONA"; : > "$ENVF"
  bash scripts/xupid_sim.sh "$ENVF" || { echo "simulator failed for $PERSONA"; continue; }
  UDID=$(sed -n 's/^UDID=//p' "$ENVF"); DEVICE=$(sed -n 's/^DEVICE=//p' "$ENVF"); export UDID DEVICE
  bash scripts/xupid_test.sh
  xcrun simctl shutdown "$UDID" 2>/dev/null
  mv results "finished/$PERSONA-run"
done
rm -rf results; mv finished results
