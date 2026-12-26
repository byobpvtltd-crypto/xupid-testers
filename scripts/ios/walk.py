"""Xupid on the iPhone simulator without an AI tester: signs in, opens every tab and page,
chats, relaunches, signs out, then signs up as a new person. Every step is a screenshot and a
line in walk.txt (ok / FAIL, what was on screen). Usage: python3 scripts/ios/walk.py <dir>
A step that fails is written down and the walk goes on."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screen import _frame_rect, run, walk  # noqa: E402

UDID, APP = os.environ["UDID"], os.environ["APP_ID"]
OUT = Path(sys.argv[1])
ALLOW = ["Allow While Using App", "Change to Always Allow", "Allow Full Access", "Allow All Photos", "Allow", "OK", "Continue"]
BAD = re.compile(r"something went wrong|couldn.t|could not|can.t reach|no connection|try again|unexpected|undefined|\bNaN\b|\[object", re.I)
results, count = [], 0
SLOW = float(os.environ.get("SLOW", "1"))   # GitHub's Macs need longer for everything


def axe(*a):
    return subprocess.run(["axe", *map(str, a), "--udid", UDID], capture_output=True, text=True, timeout=60)


def els():
    for _ in range(3):
        try:
            tree = json.loads(run("axe", "describe-ui", "--udid", UDID))
        except (json.JSONDecodeError, subprocess.TimeoutExpired):
            time.sleep(1)
            continue
        acc = []
        walk(tree, acc)
        root = tree[0] if isinstance(tree, list) and tree else tree
        size = _frame_rect((root or {}).get("frame")) or (0, 0, 393, 852)
        # icons are letters of a private font: not part of the name
        seen = [(k, re.sub(r"^[\s,]+|[\ue000-\uf8ff\U000f0000-\U0010ffff]", "", label or value).strip(" ,"), _frame_rect(f)) for k, label, value, f in acc if k not in ("Application", "Window")]
        return [e for e in seen if e[2]], size[2], size[3]
    return [], 393, 852


def find(want, field=False):
    """The first element on screen whose whole label matches; buttons before plain text."""
    found, w, h = els()
    rx = re.compile(want, re.I)
    tabs = any(e[1] in TABS and e[2][1] > h * .8 for e in found)
    # what lies over the bottom of the page: the tab bar, or a sign-up page's Continue button
    bar = min((e[2][1] for e in found if e[2][1] > h * .8 and (e[1] in TABS or e[1] == "Continue" and e[0] == "Button")), default=h)
    hits = []
    for kind, label, (x, y, ww, hh) in found:
        cx, cy = x + ww / 2, y + hh / 2
        if not (0 <= cx <= w and 0 <= cy <= h) or (field and "Field" not in kind and kind != "TextArea"):
            continue
        if cy > bar - 14 and (y < bar - 14 or tabs and not re.match(ON_BAR, label or "")):
            continue   # under the tab bar: a tap would hit the bar
        if field and not want or rx.fullmatch(label or ""):
            hits.append((0 if kind in ("Button", "Link", "RadioButton", "CheckBox", "Switch") or field else 1, cx, cy, label, x))
    return min(hits, key=lambda t: t[0]) if hits else None


def wait(want, secs=12, field=False):
    end = time.time() + secs * SLOW
    while True:
        hit = find(want, field)
        if hit or time.time() > end:
            return hit
        time.sleep(.7)


def tap(want, secs=12, scroll=0, field=False, left=False):
    hit = wait(want, secs, field)
    for _ in range(scroll):
        if hit:
            break
        swipe()
        hit = wait(want, 1, field)
    if not hit:
        raise LookupError(f"not on screen: {want}")
    for _ in range(8):   # still scrolling: a tap would only stop it
        time.sleep(.4)
        now = find(want, field)
        if not now:   # it came to rest under the tab bar: a tap there would change tabs
            swipe(short=True)
            now = wait(want, 2, field) or hit
        elif now[1:3] == hit[1:3]:
            break
        hit = now
    else:
        raise LookupError(f"never came to rest: {want}")
    axe("tap", "-x", round(hit[4] + 14 if left else hit[1]), "-y", round(hit[2]))
    time.sleep(1)


def swipe(down=True, short=False):
    _, w, h = els()
    a, b = ((h * .6, h * .45) if down else (h * .45, h * .6)) if short else (h * .7, h * .3) if down else (h * .3, h * .7)
    axe("swipe", "--start-x", round(w / 2), "--start-y", round(a), "--end-x", round(w / 2), "--end-y", round(b), "--duration", "0.4")
    time.sleep(.8)


def keys(text):
    for ch in text:
        axe("type", ch)


def typed(box=0):
    """What the box in use holds, or None when the phone doesn't say."""
    try:
        tree = json.loads(run("axe", "describe-ui", "--udid", UDID))
    except (json.JSONDecodeError, subprocess.TimeoutExpired):
        return None
    acc = []
    walk(tree, acc)
    boxes = [v for kind, _, v, _ in acc if ("Field" in kind or kind == "TextArea") and isinstance(v, str)]
    return boxes[box] if len(boxes) > box else None


def clear():
    axe("key-combo", "--modifiers", "227", "--key", "4")
    axe("key", "42")
    time.sleep(.5)


def only(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def write(text, by=lambda t: axe("type", t), box=0, name=""):
    """Types it, and again from an empty box when a slow Mac lost a key. Says so in walk.txt."""
    for turn in range(6):
        time.sleep(.6 * SLOW)
        if turn < 2:
            by(text)
        else:   # keys got lost twice: one at a time, with a rest after each
            for ch in text:
                axe("type", ch)
                time.sleep(.3 * SLOW)
        time.sleep(.6 * SLOW)
        got = typed(box)
        if got is None or only(text) in only(got):
            return
        line(f"note: typed {text!r}, the box had {got!r}")
        if turn == 5 and not got:
            return   # the phone never says what this box holds: the next step will tell
        tap(name, field=True)   # the first tap may not have reached the box
        clear()
    raise LookupError(f"could not type {text!r}")


def back():
    hit = find(r"(go )?back|.*, back|close")
    if hit:
        axe("tap", "-x", round(hit[1]), "-y", round(hit[2]))
    else:
        _, w, h = els()
        axe("gesture", "swipe-from-left-edge", "--screen-width", round(w), "--screen-height", round(h))
    time.sleep(1.2)


def running():
    return APP in run("xcrun", "simctl", "spawn", UDID, "launchctl", "list")


def asking():
    """The phone's own question on screen now: its text and the button that says yes."""
    found, *_ = els()
    if not any(re.search(r"Don.t Allow|Not to Track|Keep Only|Limit Access", e[1] or "") for e in found):
        return None
    title = next((e[1] for e in found if e[0] in ("Sheet", "Alert") and e[1]), "?")
    for want in ALLOW:
        for _, label, (x, y, w, h) in found:
            if label == want:
                return title, want, round(x + w / 2), round(y + h / 2)
    return None


ASKED = []   # every pop-up answered so far


AFTER_SWIPING = ("to use your location", "also use your location", "track your activity")


def all_asked(*wanted):
    """The pop-ups that have to have come by now. Photos only from the photo library; motion never."""
    asked = [a.lower() for a in ASKED]
    missing = [w for w in wanted if not any(w in a for a in asked)]
    early = [w for w in ("photo", "motion", "fitness") if w not in wanted and any(w in a for a in asked)]
    line(f"     pop-ups seen: {' | '.join(ASKED)}")
    if missing:
        raise LookupError(f"pop-ups that never came: {missing}")
    if early:
        raise LookupError(f"pop-ups that should not have come: {early}")
    # Notifications come first. Simulators never show that one (the app asks only on a real phone).
    order = [i for w in ("send you notifications", *AFTER_SWIPING) for i in [next((n for n, a in enumerate(asked) if w in a), None)] if i is not None]
    if order != sorted(order):
        raise LookupError(f"pop-ups in the wrong order: {asked}")


def popups(secs=20):
    """The phone's own questions, each answered yes, until none has come for a while.
    Each is left unanswered for 4 seconds first: another one must not cover it."""
    end, seen = time.time() + secs, []
    while time.time() < end:
        ask = asking()
        if ask:
            shot(f"popup {ask[0][:40]}")
            time.sleep(4)
            now = asking()
            if now and now[0] != ask[0]:
                results.append(False)
                line(f"FAIL pop-up covered before it was answered: {ask[0]} -> {now[0]}")
            ask = now or ask
            axe("tap", "-x", ask[2], "-y", ask[3])
            seen.append(ask[0])
            ASKED.append(ask[0])
            end = max(end, time.time() + 7)
        time.sleep(1)
    return seen


def line(text):
    with open(OUT / "walk.txt", "a", encoding="utf-8") as f:
        f.write(text + "\n")


def blank(raw):
    """Nothing but one colour between the clock and the home bar (242,242,242: a page that never came)."""
    from PIL import Image
    with Image.open(raw) as im:
        im = im.convert("RGB")
        w, h = im.size
        bands = im.crop((0, round(h * .08), w, round(h * .95))).getextrema()
    return max(hi - lo for lo, hi in bands) < 24


def shot(name):
    global count
    count += 1
    raw = OUT / f"{count:03d}-{re.sub('[^a-z0-9]+', '-', name.lower())}.png"
    run("xcrun", "simctl", "io", UDID, "screenshot", "--type=png", str(raw))
    found, w, h = els()
    text = [f"  {k} {label!r} x={x:.0f} y={y:.0f} w={ww:.0f} h={hh:.0f}" for k, label, (x, y, ww, hh) in found]
    with open(OUT / "screens.txt", "a", encoding="utf-8") as f:
        f.write(f"== {raw.name} {w:.0f}x{h:.0f}\n" + "\n".join(text) + "\n")
    notes = [f"message: {label}" for _, label, _ in found if label and BAD.search(label)]
    notes += [f"off the side: {label}" for k, label, (x, y, ww, hh) in found
              if label and "Text" in k and 0 <= y <= h and (x < -1 or x + ww > w + 1) and x < w and x + ww > 0]
    if len(found) < 2:
        notes.append("blank screen?")
    if not running():
        notes.append("APP NOT RUNNING")
    return raw.name, notes


def step(name, *acts):
    t, why = time.time(), ""
    try:
        if asking():
            popups(1)
        for a in acts:
            a()
    except Exception as e:  # noqa: BLE001 -- the walk goes on
        why = f"{type(e).__name__}: {e}"
    pic, notes = shot(name)
    if blank(OUT / pic):   # still blank a little later: not just a page on its way
        time.sleep(4 * SLOW)
        pic, more = shot(f"{name} still blank")
        if blank(OUT / pic):
            why = f"BLANK SCREEN {why}"
            notes += more
    results.append(not why)
    line(f"{'FAIL' if why else 'ok  '} {name} [{pic}] {time.time() - t:.0f}s {why} {'; '.join(notes)}")
    if not running():
        relaunch()
    return not why


def relaunch():
    subprocess.run(["xcrun", "simctl", "terminate", UDID, APP], capture_output=True)
    time.sleep(1)
    run("xcrun", "simctl", "launch", UDID, APP)
    time.sleep(7)


def need(want, secs=12):
    def go():
        if not wait(want, secs):
            raise LookupError(f"missing: {want}")
    return go


def gone(want):
    def go():
        if find(want):
            raise LookupError(f"still there: {want}")
    return go


def t(want, **k):
    return lambda: tap(want, **k)


def enter(number):
    tap("", field=True)
    time.sleep(2)
    shot("keyboard, phone number")
    write(number, keys)
    tap("Next", 4)
    need("Enter the code", 15)()
    time.sleep(1.5 * SLOW)
    keys("777777")   # the sixth digit sends it
    for turn in range(12):   # every digit is a 7: a slow Mac that lost some gets them one by one
        time.sleep((5 if turn == 0 else 1.5) * SLOW)
        if not find("Enter the code"):
            return
        if turn == 6:
            tap("", field=True)
        keys("7")
    raise LookupError("the code page stayed")


HOME = r"text your bestie.*|message your bestie.*|message"
TABS = ["Identity", "Matches", "Chats", "Account"]
ON_BAR = r"(Identity|Matches|Chats|Account|Talk with your bestie)(,.*)?$"


def tick(want, scroll=0):
    """Ticks a box and makes sure it is ticked: its name then starts with a tick."""
    for _ in range(4):
        if find("✓, " + want):
            return
        tap(want, left=True, scroll=scroll)
        time.sleep(1 * SLOW)
    if not find("✓, " + want):
        raise LookupError(f"TAPS IGNORED: could not tick {want}")


def turned_away():
    """Outside Pune: the photo and the intro still come, then the cupid where the bestie would open."""
    for _ in range(12):
        if find(".*we're coming.*"):
            return
        assert not find("Identity.*"), "the app opened for someone outside Pune"
        popups(3)
        if find("Start( .*)?"):
            tap("Start( .*)?", 2)
        time.sleep(1)
    need(".*we're coming.*")()


def into_app():
    """Whatever comes between signing in and the bestie: pop-ups, the intro, the taste cards."""
    for _ in range(14):
        popups(4)
        if find("One quick yes"):   # an account from before sign-up asked about AI
            shot("ai consent")
            tick("I agree to.*")
            tap("Continue", 3)
            time.sleep(3 * SLOW)
        elif find("Start( .*)?"):
            shot("intro")
            tap("Start( .*)?", 2)
        elif find("Do it later"):
            shot("taste")
            tap("Do it later", 2)
        elif find("Identity.*"):
            time.sleep(3 * SLOW)   # "Your type" opens over the bestie a moment later
            popups(5)
            if not find("Do it later") and find("Identity.*"):
                return
        time.sleep(1)
    need("Identity.*")()


def bar_shot(name="bar.png"):
    run("xcrun", "simctl", "io", UDID, "screenshot", "--type=png", str(OUT / name))
    return OUT / name


def same_bar(a, b):
    """Is the strip with the tab bar the same in both pictures? A page over the app covers it."""
    from PIL import Image, ImageChops
    strips = []
    for p in (a, b):
        with Image.open(p) as im:
            w, h = im.size
            strips.append(im.convert("L").crop((0, round(h * .9), w, round(h * .94))).resize((120, 12)))
    seen = ImageChops.difference(*strips).histogram()
    return sum(seen[24:]) < .1 * sum(seen)


def opened(row):
    """The row's page is really in front: its own window, or no tab bar any more."""
    time.sleep(12 if row in ("Privacy Policy", "Terms") else 2)
    if row in ("Privacy Policy", "Terms"):   # the phone's own browser: its text isn't in the list, so look
        if same_bar(OUT / "bar.png", bar_shot("now.png")):
            raise LookupError(f"page did not open: {row}")
        return None
    if row == "Delete account":
        return need("Delete everything")()
    if find("Talk with your bestie.*"):
        raise LookupError(f"page did not open: {row}")


def stays_sent(text):
    """What was sent must not come back into the box, not even seconds later (a word autocorrect
    was still changing: "bookshops" to "bookshop's")."""
    def go():
        held = None
        for _ in range(6):
            held = typed()
            if held and only(text)[:8] in only(held):
                raise LookupError(f"SENT MESSAGE CAME BACK: {held!r}")
            time.sleep(1)
        line(f"note: after sending {text!r} the box said {held!r}")
    return go


def said(text):
    """The sent message on screen, its last word perhaps corrected by the phone ("bookshop's")."""
    return f".*{text[:-1]}.?{text[-1]}.*"


EMPTY = r"Message to your bestie.*text your bestie.*"


def handed_back(text):
    """A message that wasn't sent is in the box again, and stays theirs to edit."""
    def go():
        got = typed()
        if only(text) not in only(got):
            raise LookupError(f"not handed back: the box holds {got!r}")
        tap("", field=True)
        axe("type", " ok")
        for _ in range(5):
            time.sleep(1)
            got = typed()
            if len(only(got)) < len(only(text)) + 2:
                raise LookupError(f"EDIT LOST after the message came back: the box holds {got!r}")
        line(f"note: edited to {got!r}")
    return go


def not_sent():
    """Messages that don't go: the server fails, and the coach holds one back."""
    fail = Path(os.environ["XUPID_TEST_DATA"]) / "fail"
    text = "how is your week going"
    fail.touch()
    try:
        step("message that fails", lambda: tap("", field=True), clear, lambda: write(text), t("Send"), lambda: time.sleep(3 * SLOW), handed_back(text))
    finally:
        fail.unlink()
    step("the same message, now sent", t("Send"), stays_sent(text), need(".*week.*"))
    text = "call me on 9000012345"
    step("message the coach holds", lambda: tap("", field=True), clear, lambda: write(text), t("Send"), need("Edit", 10))
    step("held message, edited", t("Edit"), lambda: time.sleep(2), handed_back(text))
    clear()


def messages_to_match():
    step("open a chat", t("Chats(,.*)?"), t(r"Open your chat with Rohan.*"), lambda: time.sleep(2))
    if find("Share"):   # each match starts with one question for both
        step("chat question answered", lambda: tap("", field=True), lambda: write("filter coffee, because my nani makes it every sunday morning"), t("Share"),
             lambda: time.sleep(4), gone("Share"), need(".*my nani makes it every sunday morning.*"))
    step("chat message", lambda: tap("", field=True), lambda: write("how was your sunday trek"), t("Send"), lambda: time.sleep(4),
         need(".*how was your sunday trek.*"))
    step("chat message, last word corrected", lambda: tap("", field=True), lambda: write("i love old bookshops"), t("Send"),
         stays_sent("i love old bookshops"), need(said("i love old bookshops")))
    not_sent()


def member():
    step("sign-in page", need("Sign in with your.*"))
    if not step("signed in", lambda: enter("9000001001"), into_app):
        relaunch()
        if not step("signed in, second look", lambda: enter("9000001001") if find("Sign in with your.*") else None, into_app):
            return line("STOPPED: not signed in, so the rest was not tried")
    step("location and tracking asked after the swiping", lambda: all_asked(*AFTER_SWIPING))
    for text in ("had a slow sunday with filter coffee", "i love old bookshops"):
        step("bestie message", lambda: tap("", field=True), lambda x=text: write(x), t("Send"), stays_sent(text), need(said(text)), need(EMPTY, 2))
    if os.environ.get("ONLY") == "sent":
        return messages_to_match()
    relaunch()
    step("relaunch, still signed in", need("Identity.*", 20), need(said("i love old bookshops")))
    for tab in TABS:
        step(f"tab {tab}", t(f"{tab}(,.*)?"), lambda: time.sleep(2))
        for n in (1, 2, 3):
            step(f"tab {tab} scrolled {n}", swipe)
        swipe(False), swipe(False), swipe(False)
    messages_to_match()
    step("chat menu", t("Unmatch, block or report.*"), need("Report.*"))
    step("report page", t("Report.*"))
    step("chat again", back)
    relaunch()
    for row in ("Edit profile", "Notifications", "Phone access", "Verification.*", "Safety", "Blocked people",
                "How Xupid works", "Mobile number", "Privacy Policy", "Terms", "Delete account"):
        step(f"account: {row}", t("Account(,.*)?"), bar_shot, t(f"({row})(,.*)?", scroll=5, secs=2), lambda r=row: opened(r))
        step(f"scrolled: {row}", swipe)
        relaunch()
    for look in ("Dark", "Light", "Automatic"):
        step(f"{look} look", t("Account(,.*)?"), t(look, scroll=5, secs=2))
        step(f"{look} look, bestie", t("Talk with your bestie.*"))
    step("put away and back", lambda: axe("button", "home"), lambda: time.sleep(4), lambda: run("xcrun", "simctl", "launch", UDID, APP),
         lambda: time.sleep(3), need("Identity.*"))
    step("sign out", t("Account(,.*)?"), t("Sign out", scroll=8, secs=2), lambda: time.sleep(2), need("Sign in with your.*"))


def library_opens(secs=12):
    """One tap on the plus has to be enough, also when the phone asks about Photos first.
    The library isn't in the element list, so look: it covers most of the page. (The page behind
    keeps its size in that list on iOS 26.)"""
    from PIL import Image, ImageChops

    def small(name):
        with Image.open(bar_shot(name)) as im:
            return im.convert("L").resize((60, 120))
    plus = "Choose a photo from your library"
    need(plus)()
    page = small("bar.png")
    x, y, w, h = next(e[2] for e in els()[0] if e[1] == plus)
    for _ in range(2):   # twice at once: an impatient second tap must not lose the photo
        axe("tap", "-x", round(x + w / 2), "-y", round(y + h / 2))
    popups(6)
    end = time.time() + secs * SLOW
    while time.time() < end:
        seen = ImageChops.difference(page, small("now.png")).histogram()
        if sum(seen[4:]) > .4 * sum(seen) and not popups(1):
            return True
        time.sleep(.7)
    results.append(False)
    shot("library did not open")
    line("FAIL LIBRARY DID NOT OPEN BY ITSELF after one tap; tapping again to go on")
    tap(plus)
    return False


def covered():
    """Is something (the library, its crop page) over the page library_opens() began from?"""
    from PIL import Image, ImageChops
    with Image.open(OUT / "bar.png") as a, Image.open(bar_shot("now.png")) as b:
        seen = ImageChops.difference(*(i.convert("L").resize((60, 120)) for i in (a, b))).histogram()
    return sum(seen[4:]) > .4 * sum(seen)


def newcomer(number, code, whole=True, outside=False):
    if not step("new person: code", lambda: enter(number), need("Create your account", 8)):
        return line("STOPPED: no sign-up page, so the rest was not tried")
    step("new person: name", lambda: tap("", field=True), lambda: time.sleep(2), lambda: shot("keyboard, create your account"), lambda: write("Meera"))
    if find("Invite code", field=True):
        step("new person: invite code", t("Invite code", field=True), lambda: write(code, box=1, name="Invite code"),
             lambda: axe("key", "40"))   # Return: the unticked boxes are next, and the keyboard goes
    step("new person: the two boxes", lambda: tick(r"I'm 18\+.*", 2), lambda: tick("I agree to.*", 2))
    if not step("new person: first question", t("Next"), need("I'm a")):
        return line("STOPPED: the questions never came, so the rest was not tried")
    for q, pick in (("i am", "Woman"), ("show me", "Man"), ("looking for", "Long-term")):
        step(f"question: {q}", t(pick), t("Continue"))
    step("question: birthday", need("When's your birthday.*"), lambda: time.sleep(1.5 * SLOW), lambda: keys("09031999"), t("Continue"), t("Yes, that's me"))
    step("location pop-up", lambda: popups(6))

    def city():
        tap("", field=True)
        clear()
        write("Nagpur")
        tap("Nagpur, .*", 3) if find("Nagpur, .*") else None
        tap("Continue")
    step("question: city", need("Where do you live.*"), city)
    step("question: children", need("Do you want children.*"), t("Yes"), t("Continue"))
    step("question: height", need("How tall are you.*"), need(".*Meera.*", 3), t("Continue"))
    for q in ("Do you drink.*", "Do you smoke.*", "Weed.*", "Other drugs.*"):
        def no():
            hits = [e for e in els()[0] if re.fullmatch(r"(.*, )?No", e[1] or "")]
            x, y, w, h = min(hits, key=lambda e: e[2][1])[2]
            axe("tap", "-x", round(x + w / 2), "-y", round(y + h / 2))
            time.sleep(.6)
        step(f"question: {q}", need(q), no, t("Continue"))
    step("question: faith", need("Your faith.*"), t("Not religious", scroll=2, secs=3), t("Continue"))
    step("question: summary", need("You, and them.*"))
    step("account made", t("Create my account"), need("Your best photo.*", 15))

    def photo():
        library_opens()
        time.sleep(3)
        shot("photo picker")
        pics = [e for e in els()[0] if re.search(r"photo,|image", e[1] or "", re.I) and e[2][2] < 250 and e[2][1] > 80]
        _, w, h = els()
        x, y = (pics[0][2][0] + pics[0][2][2] / 2, pics[0][2][1] + pics[0][2][3] / 2) if pics else (w * .17, h * .42)
        axe("tap", "-x", round(x), "-y", round(y))
        time.sleep(4)
        for b in ("Choose", "Done", "Use Photo", "Add"):
            if find(b):
                tap(b, 1)
                time.sleep(3)
        for up in (71, 40, 24):   # the crop page's own Choose isn't in the element list
            if wait("Change your photo", 8):
                return
            if not covered():   # back on the page, where that spot is "Log out"
                line("     back on the page without a photo yet")
                continue
            shot("crop")
            axe("tap", "-x", round(w * .885), "-y", round(h - up))
        need("Change your photo", 15)()
    step("photo chosen", photo)
    step("photos asked at the library", lambda: all_asked(*AFTER_SWIPING, "photo"))
    if outside:   # everyone finishes their account; only the bestie stays closed
        return step("MUMBAI: photo saved, then turned away before the bestie", t("Continue", secs=20), lambda: time.sleep(5), turned_away)
    step("photo saved, into the app", t("Continue", secs=20), lambda: time.sleep(5), into_app)
    if not whole:
        return None
    step("new person: bestie", lambda: tap("", field=True), lambda: write("i love old bookshops"), t("Send"), lambda: time.sleep(6),
         need(said("i love old bookshops")), need(EMPTY, 2))
    relaunch()
    step("new person: relaunch", lambda: time.sleep(3), into_app)
    for tab in TABS:
        step(f"new person: {tab}", t(f"{tab}(,.*)?"), lambda: time.sleep(1))


def store():
    """The screens for the App Store pictures: Priya's, with the first-visit notes put away."""
    run("xcrun", "simctl", "status_bar", UDID, "override", "--time", "9:41", "--dataNetwork", "wifi", "--wifiMode", "active", "--wifiBars", "3",
        "--cellularMode", "active", "--cellularBars", "4", "--batteryState", "charged", "--batteryLevel", "100")
    step("sign-in page", need("Sign in with your.*"))
    step("signed in", lambda: enter("9000001001"), into_app)

    def notes():
        for _ in range(3):
            if find("Got it"):
                tap("Got it", 2)
                time.sleep(1.5)
    for tab in TABS:
        step(f"store note {tab}", t(f"{tab}(,.*)?"), lambda: time.sleep(2), notes)
    step("store note bestie", t("Talk with your bestie.*"), lambda: time.sleep(2), notes)
    relaunch()
    step("store bestie", need("Identity.*", 20), lambda: time.sleep(4))
    for tab in ("Identity", "Matches", "Account"):
        step(f"store {tab}", t(f"{tab}(,.*)?"), lambda: time.sleep(4))
        for n in (1, 2, 3):
            step(f"store {tab} down {n}", lambda: swipe(short=True), lambda: time.sleep(3))   # the scroll bar fades
    step("store chats", t("Chats(,.*)?"), lambda: time.sleep(3))
    step("store chat", t(r"Open your chat with Rohan.*"), lambda: time.sleep(4), notes)
    step("store chat, settled", lambda: time.sleep(4))
    step("store chat up", lambda: swipe(False, short=True), lambda: time.sleep(3))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    if os.environ.get("ONLY") == "store":
        store()
        sys.exit(0 if all(results) else 1)
    if os.environ.get("ONLY") == "signups":
        step("sign-in page", need("Sign in with your.*"))
    else:
        member()
    if os.environ.get("ONLY") == "sent":   # just the messages, to try a fix quickly
        sys.exit(0 if all(results) else 1)
    if not find("Sign in with your.*"):
        relaunch()
        step("sign out, again", t("Account(,.*)?"), t("Sign out", scroll=8, secs=2), need("Sign in with your.*"))
    # Two sign-ups with a server as slow as the real one: phone dark and Xupid on Automatic, then Xupid on Light
    run("xcrun", "simctl", "ui", UDID, "appearance", "dark")
    slow = Path(os.environ["XUPID_TEST_DATA"]) / "slow"
    slow.touch()
    line("     == sign-up 1: phone Dark, Xupid Automatic, slow server")
    newcomer("9000002001", "XUPIDTEST1")
    relaunch()
    step("light, then out", into_app, t("Account(,.*)?"), t("Light", scroll=5, secs=2), t("Sign out", scroll=8, secs=2), lambda: time.sleep(3), need("Sign in with your.*"))
    line("     == sign-up 2: phone Dark, Xupid Light, slow server")
    newcomer("9000002002", "XUPIDTEST2", whole=False)
    pune = slow.with_name("pune")
    line("     == sign-up 3: Pune only, and this phone is in Mumbai")
    step("out again", into_app, t("Account(,.*)?"), t("Sign out", scroll=8, secs=2), lambda: time.sleep(3), need("Sign in with your.*"))
    pune.touch()
    run("xcrun", "simctl", "location", UDID, "set", "19.0760,72.8777")
    relaunch()
    newcomer("9000002003", "XUPIDTEST3", outside=True)
    relaunch()
    step("MUMBAI: still turned away after reopening", need(".*we're coming.*", 15))
    pune.unlink()
    slow.unlink()
    for name in ("bar.png", "now.png"):
        (OUT / name).unlink(missing_ok=True)
    print(f"Walk: {sum(results)} steps ok, {len(results) - sum(results)} failed")
    sys.exit(0 if all(results) else 1)
