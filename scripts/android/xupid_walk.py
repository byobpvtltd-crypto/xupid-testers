"""Xupid on an Android emulator, without an AI tester: signs in as the sample member Priya, opens
every tab and a chat, sends a message, opens the photo picker, sends the app away and back. Every
step is a full-size screenshot and a line in walk.txt. Usage: python3 scripts/android/xupid_walk.py <dir>"""
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APP = os.environ["APP_ID"]
OUT = Path(sys.argv[1])
TABS = ["Identity", "Matches", "Chats", "Account"]
YES = r"While using the app|Allow|Allow all the time|OK|Got it"
results, asked, n = [], [], 0


def adb(*a, raw=False):
    r = subprocess.run(["adb", *map(str, a)], capture_output=True, timeout=60)
    return r.stdout if raw else r.stdout.decode("utf-8", "replace")


def els():
    """(label, field?, package, box) of all that is on screen."""
    for _ in range(4):
        adb("shell", "rm", "-f", "/data/local/tmp/ui.xml")
        adb("shell", "uiautomator", "dump", "/data/local/tmp/ui.xml")
        xml = adb("exec-out", "cat", "/data/local/tmp/ui.xml")
        try:
            root = ET.fromstring(xml[xml.index("<"):])
        except (ValueError, ET.ParseError):
            time.sleep(1)
            continue
        out = []
        for e in root.iter("node"):
            box = [int(v) for v in re.findall(r"-?\d+", e.get("bounds", ""))]
            label = " ".join((e.get("content-desc") or e.get("text") or "").split())
            label = re.sub(r"^[\s,]+|[\ue000-\uf8ff\U000f0000-\U0010ffff]", "", label).strip(" ,")
            field = e.get("class", "").endswith("EditText")
            if len(box) == 4 and box[2] > box[0] and box[3] > box[1] and (label or field):
                out.append((label, field, e.get("package", ""), box, e.get("clickable") == "true"))
        return out
    return []


def find(want, field=False):
    rx = re.compile(want, re.I)
    hits = [e for e in els() if (e[1] if field else rx.fullmatch(e[0]))]
    return max(hits, key=lambda e: e[4], default=None)


def wait(want, secs=15, field=False):
    end = time.time() + secs
    while True:
        hit = find(want, field)
        if hit or time.time() > end:
            return hit
        time.sleep(.5)


def press(e, left=False):
    x1, y1, x2, y2 = e[3]
    adb("shell", "input", "tap", x1 + 36 if left else (x1 + x2) // 2, (y1 + y2) // 2)
    time.sleep(1.2)


def tap(want, secs=15, field=False, left=False, scroll=0):
    hit = wait(want, secs, field)
    for _ in range(scroll):
        if hit:
            break
        swipe()
        hit = wait(want, 1, field)
    if not hit:
        raise LookupError(f"not on screen: {want}")
    time.sleep(.6)
    press(find(want, field) or hit, left)


def t(want, **k):
    return lambda: tap(want, **k)


def need(want, secs=15):
    def go():
        if not wait(want, secs):
            raise LookupError(f"missing: {want}")
    return go


def swipe(up=True):
    a, b = (1650, 950) if up else (950, 1650)
    adb("shell", "input", "swipe", 540, a, 540, b, 500)
    time.sleep(1.5)


def line(text):
    with open(OUT / "walk.txt", "a", encoding="utf-8") as f:
        f.write(text + "\n")


def shot(name):
    global n
    n += 1
    png = adb("exec-out", "screencap", "-p", raw=True)
    file = OUT / f"{n:03d}-{re.sub('[^a-z0-9]+', '-', name.lower())}.png"
    file.write_bytes(png[png.find(b"\x89PNG"):])
    with open(OUT / "screens.txt", "a", encoding="utf-8") as f:
        f.write(f"== {file.name}\n" + "\n".join(f"  {e[0]!r} {e[2]} {e[3]}" for e in els()) + "\n")
    return file.name


def popups(secs=6):
    """Android's own questions, each answered yes and noted."""
    end = time.time() + secs
    while time.time() < end:
        seen = els()
        system = [e for e in seen if "permissioncontroller" in e[2]]
        if system:
            asked.append(max((e[0] for e in system), key=len))
            shot("popup")
            hit = next((e for e in system if re.fullmatch(YES, e[0], re.I)), None)
            if not hit:
                raise LookupError(f"no yes on: {asked[-1]}")
            press(hit)
            end = max(end, time.time() + 5)
        time.sleep(.7)


def step(name, *acts):
    why = ""
    try:
        for a in acts:
            a()
    except Exception as e:  # noqa: BLE001 -- the walk goes on
        why = f"{type(e).__name__}: {e}"
    pic = shot(name)
    if not adb("shell", "pidof", APP).strip():
        why += " APP NOT RUNNING"
        adb("shell", "monkey", "-p", APP, "-c", "android.intent.category.LAUNCHER", "1")
        time.sleep(8)
    results.append(not why)
    line(f"{'FAIL' if why else 'ok  '} {name} [{pic}] {why}")


def sign_in():
    tap("", field=True)
    adb("shell", "input", "text", "9000001001")
    time.sleep(1)
    tap("Next", 5)
    need("Enter the code")()
    time.sleep(1.5)
    adb("shell", "input", "text", "777777")
    time.sleep(5)
    if find("Enter the code"):
        raise LookupError("the code page stayed")


def into_app():
    for _ in range(16):
        popups(4)
        if find("One quick yes"):
            shot("ai consent")
            if not find("✓, I agree to.*"):
                tap("I agree to.*", left=True)
            tap("Continue", 3)
            time.sleep(3)
        elif find("Start( .*)?"):
            shot("intro")
            tap("Start( .*)?", 2)
        elif find("Do it later"):
            shot("taste")
            tap("Do it later", 2)
        elif find("Identity.*"):
            time.sleep(3)
            popups(5)
            if not find("Do it later") and find("Identity.*"):
                return
        time.sleep(1)
    need("Identity.*")()


def notes():
    for _ in range(3):
        if find("Got it"):
            tap("Got it", 2)
            time.sleep(1)


def relaunch():
    adb("shell", "am", "force-stop", APP)
    adb("shell", "monkey", "-p", APP, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(8)


def rest(secs=3):
    return lambda: time.sleep(secs)


def picker():
    """The photo library opens straight away: no permission question."""
    tap(r"\+ Add photo|Add a photo.*|Add photos?.*", 6, scroll=2)
    tap("Choose from library", 5)
    time.sleep(4)
    seen = els()
    if any("permissioncontroller" in e[2] for e in seen):
        raise LookupError(f"a pop-up came: {[e[0] for e in seen][:4]}")
    if all(e[2] in (APP, "com.android.systemui") for e in seen):
        raise LookupError("the picker did not open")
    line(f"     picker: {sorted({e[2] for e in seen})}")


def sent():
    tap("", field=True)
    adb("shell", "input", "text", "sunday%sworks")
    time.sleep(1)
    shot("typing in a chat")
    tap("Send", 5)   # not "Send a sticker or GIF"
    need(".*sunday works.*", 8)()


def background():
    adb("shell", "input", "keyevent", "KEYCODE_HOME")
    time.sleep(5)
    adb("shell", "monkey", "-p", APP, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(4)
    need("Identity.*|.*sunday works.*")()


OUT.mkdir(parents=True, exist_ok=True)
relaunch()
step("sign-in page", need("Sign in with your.*", 40))
step("signed in", sign_in, into_app)
line("     pop-ups: " + " | ".join(asked))
bad = [a for a in asked if re.search("photo|media|physical|all the time", a, re.I)]
results.append(not bad)
line(f"{'FAIL' if bad else 'ok  '} only the pop-ups we chose {bad or ''}")
for tab in TABS:
    step(f"note {tab}", t(f"{tab}(,.*)?"), rest(2), notes)
step("note bestie", t("Talk with your bestie.*"), rest(2), notes)
relaunch()
step("store bestie", need("Identity.*", 25), rest())
for tab in ("Identity", "Matches"):
    step(f"store {tab}", t(f"{tab}(,.*)?"), rest())
    for i in (1, 2, 3):
        step(f"store {tab} down {i}", swipe, rest(2))
step("store chats", t("Chats(,.*)?"), rest())
step("store chat", t("Open your chat with Rohan.*"), rest(4), notes, rest(2))
step("send a message", sent)
step("away and back", background)
relaunch()
step("store account", t("Account(,.*)?"), rest())
for i in (1, 2):
    step(f"store account down {i}", swipe, rest(2))
step("account again", t("Chats(,.*)?"), t("Account(,.*)?"), lambda: swipe(False), lambda: swipe(False))
step("edit profile", t("Edit profile"), rest())
step("photo picker", picker)
relaunch()
step("phone access", t("Account(,.*)?"), t("Phone access.*", scroll=3), need("Phone access is.*"))
crash = adb("logcat", "-d", "-b", "crash")
(OUT / "crash.log").write_text(crash, encoding="utf-8")
(OUT / "js.log").write_text(adb("logcat", "-d", "ReactNativeJS:W", "AndroidRuntime:E", "*:S"), encoding="utf-8")
(OUT / "permissions.txt").write_text(adb("shell", "dumpsys", "package", APP), encoding="utf-8")
print(f"Walk: {sum(results)} steps ok, {len(results) - sum(results)} failed, crashes {crash.count('FATAL EXCEPTION')}")
sys.exit(0 if all(results) else 1)
