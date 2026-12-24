#!/usr/bin/env bash
# Creates and boots the persona's simulator (same steps as agent-testers.yml).
# $1: the file that carries UDID to the next steps
set -eo pipefail
# Software keyboard on screen, like a real phone
defaults write com.apple.iphonesimulator ConnectHardwareKeyboard -bool false
python3 scripts/ios/create_sim.py "$SIMULATOR" "$IOS_MAJOR" | tee -a "$1" > "$RUNNER_TEMP/sim.env"
UDID=$(grep '^UDID=' "$RUNNER_TEMP/sim.env" | cut -d= -f2)
xcrun simctl boot "$UDID" && xcrun simctl bootstatus "$UDID" -b >/dev/null
d() { xcrun simctl spawn "$UDID" defaults write "$@"; }
L="${LOCALE:-en-US}"
d -g AppleLanguages -array "$L"; d -g AppleLocale -string "${L/-/_}"
# Synthetic key events are US key codes: keep a US QWERTY layout,
# otherwise on AZERTY "a" becomes "q" and Cmd+A becomes Cmd+Q (quits the app)
d -g AppleKeyboards -array "en_US@sw=QWERTY;hw=US"
d com.apple.Preferences KeyboardLastUsed -string "en_US@sw=QWERTY;hw=US"
for k in KeyboardAutocapitalization KeyboardAutocorrection KeyboardPrediction KeyboardCheckSpelling; do d com.apple.Preferences $k -bool NO; done
# No keyboard tips on first typing ("slide to type"): recent iOS reads com.apple.keyboard.preferences
for k in DidShowContinuousPathIntroduction KeyboardDidShowProductivityTutorial DidShowGestureKeyboardIntroduction; do
  d com.apple.Preferences $k -bool YES; d com.apple.keyboard.preferences $k -bool YES
done
xcrun simctl shutdown "$UDID" && xcrun simctl boot "$UDID" && xcrun simctl bootstatus "$UDID" -b >/dev/null
