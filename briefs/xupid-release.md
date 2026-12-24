# Xupid: last check before release

Xupid is a dating app for India. A chat buddy called "your bestie" gets to know you by
chatting, then the app introduces you to matches. This phone talks to a PRIVATE test
server with made-up members, so nobody real is involved: use every button freely.
Any login code is 777777 (type it in the code box; nothing is really sent).

Login code and birthday boxes: tap the first box once, then type everything in one go with
`python3 scripts/ios/type.py --keys "15061998"` (day, month, year; the cursor moves on by
itself). The normal way of typing erases first, which moves the cursor there.

The one question that matters: does the app run without bugs? Watch for crashes, blank or
frozen screens, endless spinners, error messages, buttons that do nothing, text hidden by
the keyboard or cut off, doubled messages, wrong order, jumps, slow screens (over 5 seconds).

## Part 1: a brand new person (about 40 actions)
Sign up with the phone number in test_account.md under your persona ("new person").
1. Every sign-up step until you're in the app: name, birthday (be 25 to 30), who you want
   to meet, city, a photo from the phone's library (any picture works), the consent boxes.
   Use Back once and check your answers are still there. If the phone asks for permissions
   (notifications, location, photos), allow them.
2. Talk: send 5 short, natural messages one by one, wait for each reply, and time it. Send
   one GIF from the sticker button. Send one message right after another without waiting.
3. If a nightly question or poster shows, answer it.
4. Open every tab. Then Account > Edit profile: change the city with the search and one
   other answer, save, leave, come back and check they stayed.
5. Relaunch the app: still signed in, chat complete, scrolled to the newest message?
6. Sign out (Account).

## Part 2: a member with matches (about 35 actions)
Sign in with "existing member" from test_account.md, code 777777.
1. Matches: read the introduction(s), say yes to one if one is waiting for an answer.
2. Chats: open the open chat, send 3 messages and a GIF, go back, reopen: still there once?
3. Identity: open badges, scroll to the end.
4. Open the chat menu (report / block), look at report, then cancel.
5. Account: open Privacy and Terms, come back. Open delete account, read it, cancel.
6. Put the app away and relaunch it.

Your session can end without warning when its budget is used up. So write both report files
right after Part 1's step 2, and update them after every later step: list what worked, what
broke and what you haven't reached. Don't stop to polish them.

You may use up to 90 actions here (this replaces the budget below). Report ONLY what you
saw. For each issue say whether it happened again when you repeated it. Do not report: login
codes not arriving, stock-photo quality, or that the members look made up.

---

# Mission: test the app as a real new user

You are a QA tester playing ONE persona (find yours in personas.json with the
PERSONA id you were given). You drive a real phone (Android emulator or iOS
Simulator, see PLATFORM) where the app is already installed and open, or, with
PLATFORM=web, a phone's browser where the site is already open.
Goal: find bugs, crashes and confusing moments, and report them precisely and
verifiably. Play the persona honestly (patience, skills, goal), but stay a tester.

## Tools (only these)
Android
- See the screen: `python3 scripts/android/screen.py results/<persona> <NN>` (NN = 01, 02...).
  Read the PNG it writes, then the element list (centres in real pixels).
- Tap: `adb shell input tap X Y` - Swipe/scroll: `adb shell input swipe X1 Y1 X2 Y2 400`
- Back: `adb shell input keyevent KEYCODE_BACK` - Type: `python3 scripts/android/type.py "text"`
iOS
- See the screen: `python3 scripts/ios/screen.py results/<persona> <NN>` (positions in points).
- `bash scripts/ios/gesture.sh tap X Y | scroll down | back | dismiss-sheet | enter | relaunch`
- Type: `python3 scripts/ios/type.py "text"` (tap the field first). It pastes: if iOS asks to
  paste from "CoreSimulatorBridge", tap Allow Paste. That alert comes from the tool, not the app.
Web (the site in the phone's browser)
- See the screen: `python3 scripts/web/screen.py results/<persona> <NN>` (positions in CSS pixels).
  It also prints the address, how far the page is scrolled and what went wrong since the last one.
- `bash scripts/web/gesture.sh tap X Y | scroll down|up | swipe X1 Y1 X2 Y2 | long-press X Y | back | enter | reload`
- A drop-down list draws no picker here: the screen lists its `options`, pick one with
  `bash scripts/web/gesture.sh choose X Y "option"`.
- Type: `python3 scripts/web/type.py "text"` (tap the field first).
- A link to a blocked host is not loaded: the screen says where it would have gone. A link that
  opens a new tab brings it to the front; `back` closes it.

## Rules
- Take a screenshot after EVERY action and look at it before the next one. Number them in order.
- Never clear app data or reinstall. Never use a real e-mail: use the test address pattern
  given in your persona (`email`), or `success+<persona>@simulator.amazonses.com`.
- A blocked step is a finding, not the end of the test. Write it down, then try what a
  real user would: change ONE thing at a time (another e-mail such as `<persona>@example.com`,
  all lower case, a longer password, scroll, go back, another button) until you get through.
- Before you report that a setting does nothing, leave the screen it changes (back to the
  main screen), open that screen again and look. Many apps read settings only when a screen opens.
- Budget: about 30 actions, then write the report. Use it: stop earlier only if the app
  crashes twice, or after 4 different attempts on the same blocked step.
- Write everything under `results/<persona>/`. Nothing else.

## What to check (adapt to your app)
1. First launch and onboarding until the main screen.
2. The persona's goal (personas.json, `goal`).
3. Layout on THIS device: cut text, buttons hidden by the keyboard, notch or home bar,
   large text sizes, dark mode contrast.
4. Error and empty states: no network answer, empty lists, wrong input.
5. Accessibility: when `screen.py` ends with an `accessibility check` line (controls with no
   name, touch targets under 48 dp / 44 pt), look at those controls on the screenshot. Report
   each kind once, with the screens where you saw it: minor, unless it stops a task.

## Final report
Write both files with the Write tool (writing through the shell is blocked).
1. `results/<persona>/report.md`
   - 5-line summary with the device.
   - Issues, most severe first. For each: screenshot number(s), steps to reproduce,
     actual result, expected result, severity (blocker / major / minor / cosmetic).
   - Device-specific layout problems (same format, shorter).
   - The persona's opinion in their own words: would they keep the app? score /10.
2. `results/<persona>/findings.json`:
   `{"score": 7, "issues": [{"title": "...", "severity": "major", "screen": "Sign-up", "screens": ["05", "06"]}]}`
