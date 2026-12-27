"""Made-up people who really use the app (its browser build) on a private server, all at once.
Each one signs up, adds a photo, swipes, texts the bestie, answers introductions, chats with
the person they matched, looks around, then reports, blocks, unmatches, deletes or signs out.
  python use_app.py <shard> <people> <photos folder> <out folder>
Every step ends as ok, FAIL (with a screenshot) or skipped; nothing here judges the design."""
import asyncio
import json
import os
import random
import re
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from playwright.async_api import async_playwright, expect

sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("CROWD_APPS", "{}")
from people import people  # noqa: E402

APP, API = "http://localhost:8090", "http://localhost:8000"
SHARD, N, PHOTOS, OUT = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
OUT.mkdir(parents=True, exist_ok=True)
CODE = "777777"
rng = random.Random(1000 + SHARD)

# Long enough to count as an answer; each bears on a side of a person the server looks for.
SAYS = [
    "i went out with friends last night, we met friends from college after ages",
    "i planned my whole goa trip months ahead, i even made a budget sheet",
    "my goal is to build a career i am proud of before thirty",
    "i feel so happy when my family is together for sunday lunch",
    "honestly i love learning new recipes and explore a new cafe every week",
    "haha i was joking the whole time and nobody at work got it",
    "i open up slowly but then i share my feelings with people close to me",
    "i stay calm when things go wrong, my friends call me level headed",
]
HELLO = ["hey! your chai answer made me smile", "what are you doing this weekend?", "have you been to the new cafe on fc road?",
         "i have a trek planned on sunday, do you like treks?", "that is so true, same here"]


def plain(name):
    return re.compile(rf"^\W*{re.escape(name)}\W*$")


class Skip(Exception):
    pass


class Person:
    def __init__(self, i, who):
        self.i, self.who, self.steps, self.problems, self.shots = i, who, [], [], 0
        self.phone = f"98{SHARD:02d}{i:02d}4321"
        self.first = who["name"].split()[0]
        self.asked, self.wrote, self.got = set(), set(), set()
        self.partner, self.deleted, self.t0 = None, False, time.time()

    # ---- keeping notes
    def note(self, name, status, detail=""):
        self.steps.append({"step": name, "status": status, "detail": str(detail)[:600], "at": round(time.time() - self.t0)})

    def problem(self, kind, text):
        if len(self.problems) < 80:
            self.problems.append({"kind": kind, "text": str(text)[:500], "step": getattr(self, "now", ""), "at": round(time.time() - self.t0)})

    async def shot(self, name):
        self.shots += 1
        f = OUT / f"s{SHARD:02d}p{self.i:02d}-{self.shots:02d}-{re.sub(r'[^a-z0-9]+', '-', name.lower())[:40]}"
        try:
            await self.page.screenshot(path=f"{f}.jpg", type="jpeg", quality=55, timeout=8000)
            f.with_suffix(".txt").write_text(self.page.url + "\n" + await self.text(), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            self.problem("screenshot", e)

    @asynccontextmanager
    async def step(self, name, must=False):
        self.now = name
        try:
            yield
            self.note(name, "ok")
        except Skip as e:
            self.note(name, "skipped", e)
        except Exception as e:  # noqa: BLE001
            self.note(name, "FAIL", re.sub(r"\s+", " ", str(e)))
            await self.shot(name)
            if must:
                raise

    # ---- hands and eyes
    async def text(self):
        return await self.page.evaluate("document.body.innerText")

    def el(self, role, name, exact=True):
        if exact and isinstance(name, str):   # an icon beside the word is part of its name in a browser
            name = plain(name)
        return self.page.get_by_role(role, name=name, exact=exact).locator("visible=true").last

    def words(self, t, exact=True):
        return self.page.get_by_text(t, exact=exact).locator("visible=true").last

    async def tap(self, name, role="button", exact=True, timeout=15000):
        await self.el(role, name, exact).click(timeout=timeout)

    async def there(self, loc, ms=1500):
        try:
            await loc.wait_for(state="visible", timeout=ms)
            return True
        except Exception:  # noqa: BLE001
            return False

    async def tidy(self):
        for name in ("Got it", "Not now"):
            b = self.el("button", name)
            if await b.count():
                try:
                    await b.click(timeout=2000)
                    await self.page.wait_for_timeout(400)
                except Exception:  # noqa: BLE001 -- it left by itself
                    pass

    async def tab(self, name):
        await self.tap(name, role="tab")
        await self.page.wait_for_timeout(700)
        await self.tidy()

    async def swipe(self, box, right):
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        async def finger(kind, x=None, y=None):   # a real touch: a mouse would pick the picture up instead
            await self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if x is None else [{"x": x, "y": y}]})
        await finger("touchStart", x, y)
        for k in range(1, 11):
            await finger("touchMove", x + (1 if right else -1) * 17 * k, y + k / 2)
            await asyncio.sleep(.016)
        await finger("touchEnd")

    async def reopen(self, path=""):
        """Closes and opens the app. Unfinished swiping is offered again each time."""
        await self.page.goto(APP + path)
        later = self.el("button", "Do it later")
        if self.i % 15 in (5, 6) and await self.there(later, 5000):
            await later.click()
        await self.el("tab", "Account").wait_for(timeout=30000)

    # ---- the visit
    async def start(self, browser):
        geo = {"geolocation": {"latitude": 18.52 + rng.random() / 20, "longitude": 73.84 + rng.random() / 20},
               "permissions": ["geolocation"]} if self.i % 5 else {}
        self.ctx = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, is_mobile=True,
                                             has_touch=True, locale="en-IN", timezone_id="Asia/Kolkata", **geo)
        self.page = p = await self.ctx.new_page()
        p.set_default_timeout(20000)
        self.cdp = await self.ctx.new_cdp_session(p)
        p.on("pageerror", lambda e: self.problem("app error", e))
        p.on("console", lambda m: self.problem("console", m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        p.on("response", lambda r: self.problem(f"answer {r.status}", f"{r.request.method} {re.sub(r'[?].*', '', r.url)}") if r.status >= 400 else None)
        p.on("requestfailed", lambda r: self.problem("no answer", f"{r.method} {re.sub(r'[?].*', '', r.url)} {r.failure}")
             if "ERR_ABORTED" not in str(r.failure) else None)

        async def dialog(d):
            await d.accept()
        p.on("dialog", dialog)

    async def sign_in(self, wrong_code=False):
        await self.page.get_by_role("textbox", name="Mobile number, +91").fill(self.phone)
        await self.tap("Next")
        code = self.page.get_by_label("6-digit code")
        await code.wait_for()
        if wrong_code:
            await code.fill("123456")
            await expect(self.page.get_by_role("alert").first).to_be_visible()
            self.note("a wrong code is refused", "ok")
        await code.fill(CODE)

    async def details(self, bad_invite=False):
        await self.page.get_by_label("First name").fill(self.first)
        invite = self.page.get_by_label("Invite code")
        if bad_invite:
            await invite.fill("NOTREAL99")
        else:
            await invite.fill(f"CROWD{self.i:03d}")
        for k in range(2):
            box = self.page.get_by_role("checkbox").nth(k)
            if (await box.inner_text()).strip()[:1] == "I":   # no tick drawn in front of the words yet
                await box.click(position={"x": 10, "y": 10})
        await self.tap("Next")
        if bad_invite:
            await expect(self.words("invite code didn't work", exact=False)).to_be_visible()
            self.note("a made-up invite code is refused", "ok")
            await invite.fill(f"CROWD{self.i:03d}")
            await self.tap("Next")
        await self.page.wait_for_url("**/basics")

    async def basics(self, reload_at=None, too_young=False):
        """Answers whatever question is showing, by its title, until the account is made."""
        w, p = self.who, self.page
        me, them = ("Woman", "Man") if w["gender"] == "woman" else ("Man", "Woman")
        r = random.Random(self.phone)
        last, stuck = "", 0
        for _ in range(40):
            await p.wait_for_timeout(350)
            heads = p.get_by_role("heading").locator("visible=true")
            title = (await heads.first.inner_text()) if await heads.count() else ""
            if title == "Your best photo" or "/basics" not in p.url:
                return
            stuck = stuck + 1 if title == last else 0
            last = title
            if stuck > 3:
                raise AssertionError(f"stuck on the question '{title}'")
            if title == reload_at:
                self.note("closed the app halfway through sign-up", "ok")
                await p.goto(APP)
                await self.sign_in()
                await self.details()
                reload_at = None
                continue
            radio = lambda name, nth=0: p.get_by_role("radio", name=plain(name)).locator("visible=true").nth(nth)  # noqa: E731
            if title == "I'm a":
                await radio(me).click()
            elif title == "Show me":
                await radio(them).click()
            elif title == "Looking for":
                await radio(r.choice(["Long-term", "Short-term", "Not sure yet"])).click()
            elif title == "When's your birthday?":
                y = 2026 - w["age"] - 1
                for label, v in (("Day", "14"), ("Month", "03"), ("Year", str(2012 if too_young else y))):
                    await p.get_by_label(label, exact=True).fill(v)
                if too_young:
                    await expect(self.words("Xupid is for people 18 and over.")).to_be_visible()
                    self.note("someone under 18 is refused", "ok")
                    await p.get_by_label("Year", exact=True).fill(str(y))
                    too_young = False
                await self.tap("Continue")
                await self.tap("Yes, that's me")
                continue
            elif title == "Where do you live?":
                await p.get_by_label("City", exact=True).fill("Pune")
            elif title == "Do you want children?":
                await radio(r.choice(["Yes", "Open to it", "Not sure"])).click()
            elif title in ("Do you drink?", "Do you smoke?", "Weed?", "Other drugs?"):
                await radio({"Do you drink?": r.choice(["Sometimes", "No"])}.get(title, "No")).click()
            elif title == "Your faith":
                await radio(r.choice(["Hindu", "Hindu", "Muslim", "Christian", "Not religious"])).click()
            elif title == "You, and them":
                await self.tap("Create my account")
                await p.wait_for_url(lambda u: "/basics" not in u, timeout=30000)
                return
            elif title != "How tall are you?" and await self.el("button", "Skip").count():
                await self.tap("Skip")
                continue
            await self.tap("Continue")
        raise AssertionError("the questions never ended")

    async def photo(self):
        files = sorted(PHOTOS.glob("f*.jpg" if self.who["gender"] == "woman" else "m*.jpg")) or sorted(PHOTOS.glob("*.jpg"))
        async with self.page.expect_file_chooser() as fc:
            await self.words("From library").click()
        await (await fc.value).set_files(files[(SHARD * 7 + self.i) % len(files)])
        await expect(self.words("Change")).to_be_visible(timeout=30000)
        await self.tap("Continue")

    async def swiping(self):
        """'Your type': learns the swipe, then likes or passes until the photos end."""
        p = self.page
        mode = {5: "later", 6: "half"}.get(self.i % 15, "all")
        chat = p.get_by_label("Message to your bestie")
        count, turn, moved = 0, 0, 0
        await self.el("heading", re.compile("your.type"), False).wait_for(timeout=25000)
        for _ in range(260):
            if await chat.locator("visible=true").count() and not await self.words(re.compile(r"^\d+ of \d+$")).count():
                return self.note(f"swiping ended ({mode})", "ok", f"{count} swiped")
            lesson = p.get_by_label(re.compile(r"^(Like them|Not for you|Just examples|\d+ of \d+ done)")).locator("visible=true")
            card = p.get_by_label(re.compile("^Example photo. Swipe")).locator("visible=true")
            if await self.el("button", "Keep going").count():
                await self.tap("Finish later" if mode == "half" else "Keep going")
            elif await lesson.count():
                if mode == "later":
                    await self.tap("Do it later")
                else:
                    label = await lesson.first.get_attribute("aria-label")
                    box = await lesson.first.bounding_box()
                    if box:
                        await self.swipe(box, "right" in label)
                    turn += 1
                    if turn > 12:
                        raise AssertionError("the swipe lesson does not move on")
            elif await card.count():
                try:
                    was = await self.words(re.compile(r"^\d+ of \d+$")).inner_text(timeout=1500)
                except Exception:  # noqa: BLE001 -- the last photo just went
                    continue
                box = await card.first.bounding_box()
                if box:
                    await self.swipe(box, rng.random() < .5)
                    count += 1
                await p.wait_for_timeout(330)
                now = self.words(re.compile(r"^\d+ of \d+$"))
                try:
                    moved += await now.inner_text(timeout=800) != was
                except Exception:  # noqa: BLE001 -- it closed: that was the last one
                    moved += 1
                if count == 12 and moved < 4:
                    raise AssertionError(f"only {moved} of 12 swipes moved to the next photo")
                continue
            await p.wait_for_timeout(450)
        raise AssertionError(f"the photos never ended ({count} swiped)")

    async def say(self, text):
        box = self.page.get_by_label("Message to your bestie")
        await box.fill(text)
        async with self.page.expect_response(lambda r: r.url.endswith("/chat") and r.request.method == "POST", timeout=45000) as got:
            for _ in range(12):       # while the bestie types, Send does nothing
                await self.tap("Send")
                await self.page.wait_for_timeout(500)
                if not await box.input_value():
                    break
        r = await got.value
        assert r.status == 200, f"the bestie's answer came back as {r.status}"
        assert (await r.json()).get("reply") is not None, "no reply from the bestie"
        await expect(self.words(text)).to_be_visible()
        await self.page.wait_for_timeout(500)

    async def bestie(self):
        for t in random.Random(self.phone + "s").sample(SAYS, 7):
            await self.say(t)

    async def sticker(self):
        await self.tap("Send a sticker or GIF")
        pick = self.page.get_by_role("button", name=re.compile("^Send: ")).locator("visible=true").first
        if not await self.there(pick, 8000):
            await self.tap("Close", timeout=3000) if await self.el("button", "Close").count() else await self.page.get_by_label("Close").last.click(position={"x": 100, "y": 40})
            raise AssertionError("no stickers to choose from")
        async with self.page.expect_response(lambda r: "/chat" in r.url and r.request.method == "POST", timeout=45000) as got:
            await pick.click()
        assert (await got.value).status == 200

    async def tonight(self):
        await self.words("I bet I can guess your answer").click()
        await self.words("Your bestie’s guess is locked in.").wait_for()
        if self.i % 6 == 0:
            await self.words("I went out tonight").click()
            await self.words("With friends or family").click()
        else:
            opts = self.page.get_by_role("button").locator("visible=true")
            names = [await opts.nth(k).inner_text() for k in range(await opts.count())]
            pick = next(n for n in names if re.search(r"[A-Za-z]{2}", n) and n.strip() not in ("I went out tonight", "Close", "Back"))
            await self.words(pick.strip()).click()
            await self.words(re.compile("^(Knew it.|You surprised me.)$")).wait_for()
            await self.words(re.compile("(in a row|I have something for you)$")).click()
        for _ in range(4):
            await self.page.wait_for_timeout(700)
            for name in ("Not now", "Keep this", "Good", "Later", "I have something for you", "Done"):
                b = self.words(name)
                if await b.count():
                    await b.click()
                    break
            if await self.page.get_by_label("Message to your bestie").locator("visible=true").count():
                return
        await self.page.get_by_label("Message to your bestie").locator("visible=true").wait_for(timeout=5000)

    async def meet(self, until):
        """Opens Matches until someone is introduced, and answers everyone."""
        said, yes = 0, 0
        while time.time() < until:
            await self.tab("Matches")
            for _ in range(6):
                await self.tidy()
                b = self.el("button", "Connect")
                if not await self.there(b, 2500):
                    break
                no = self.i % 15 == 12 and not said       # one of them passes on the first person
                await (self.page.get_by_role("button", name=plain("Pass" if no else "Connect")).locator("visible=true").first).click()
                said, yes = said + 1, yes + (not no)
                await self.page.wait_for_timeout(1500)
                hi = self.el("button", "Say hi")
                if await hi.count():
                    self.note("a mutual yes", "ok")
                    await self.tap("Later")
            await self.tab("Chats")
            rows = self.page.get_by_role("button", name=re.compile("^Open your chat with ")).locator("visible=true")
            if await self.there(rows.first, 2000):
                return said
            await asyncio.sleep(6)
        t = await self.text()
        raise AssertionError(f"nobody to chat with after waiting (answered {said}). Chats says: {t[:200]}")

    async def open_chat(self):
        await self.tab("Chats")
        row = self.page.get_by_role("button", name=re.compile("^Open your chat with ")).locator("visible=true").first
        self.partner = (await row.get_attribute("aria-label")).removeprefix("Open your chat with ")
        await row.click()
        await self.page.get_by_label(re.compile("^Unmatch, block or report")).last.wait_for()
        self.chat_url = self.page.url

    async def chats(self, until):
        """Goes round every chat: answers the shared question, writes once it is open, reads what came."""
        p, self.asked, self.wrote, self.got = self.page, set(), set(), set()
        while time.time() < until:
            await self.reopen("/chats")
            rows = p.get_by_role("button", name=re.compile("^Open your chat with ")).locator("visible=true")
            await rows.first.wait_for()
            many = min(await rows.count(), 5)
            for k in range(many):
                await rows.nth(k).wait_for()
                await rows.nth(k).click()
                await p.get_by_label(re.compile("^Unmatch, block or report")).last.wait_for()
                await p.wait_for_timeout(1200)
                chat = p.url
                ans = p.get_by_label("Your answer").locator("visible=true")
                if await ans.count():
                    await ans.fill("filter coffee, because my nani made it with so much love every rainy evening")
                    await self.words("Share").click()
                    await expect(ans).to_have_count(0, timeout=15000)
                    self.asked.add(chat)
                    await p.wait_for_timeout(800)
                box = self.composer()
                if chat not in self.wrote and await box.count() and await box.is_editable():
                    for h in range(2):
                        await self.write(f"{HELLO[(self.i + h) % 5]} ({self.first} {self.i})")
                    self.wrote.add(chat)
                if any(int(n) != self.i for n in re.findall(r"\(\w+ (\d+)\)", await self.text())):
                    self.got.add(chat)
                await p.go_back()
                await p.wait_for_timeout(700)
            if self.got and len(self.wrote) >= many:
                return
            await asyncio.sleep(4)

    def composer(self):
        return self.page.get_by_label(re.compile("^Message .*…$")).locator("visible=true").last

    async def write(self, text):
        await self.composer().fill(text)
        async with self.page.expect_response(lambda r: r.url.endswith("/messages") and r.request.method == "POST", timeout=30000) as got:
            await self.tap("Send")
        r = await got.value
        assert r.status == 200, f"sending gave {r.status}"
        body = await r.json()
        await self.page.wait_for_timeout(900)
        assert body.get("ok"), f"a friendly message was held back: {str(body)[:200]}"
        n = await self.page.get_by_text(text, exact=True).locator("visible=true").count()
        assert n == 1, f"my message shows {n} times"

    async def cruel(self):
        """A nasty message has to be stopped with a word of warning before it goes."""
        p = self.page
        await self.open_chat()
        await self.composer().fill("you are so ugly and stupid")
        await self.tap("Send")
        warned = p.get_by_text(re.compile("^(Are you sure\\?|Quick thought before you send)$")).locator("visible=true")
        await expect(warned.last).to_be_visible(timeout=8000)

    async def look_around(self):
        p = self.page
        async with self.step("Identity opens"):
            await self.tab("Identity")
            assert len(await self.text()) > 60, "Identity is empty"
        async with self.step("Account opens"):
            await self.tab("Account")
            await self.el("button", "Edit profile").wait_for()
        for label, sign in (("Notifications", "Quiet hours"), ("Safety", "Blocked people"), ("Blocked people", None), ("How Xupid works", None), ("Verification", "Take selfie"), ("Phone access", None)):
            async with self.step(f"Account: {label}"):
                await self.tab("Account")
                row = p.get_by_role("button", name=re.compile(rf"^\W*{label}(,|$)")).locator("visible=true").last
                if not await row.count():
                    raise Skip("not in the browser version")
                await row.click()
                await p.wait_for_timeout(900)
                assert not p.url.endswith("/account"), "tapping it opened nothing"
                if sign:
                    await self.words(sign).wait_for()
                await p.go_back()
                await p.wait_for_timeout(500)
        async with self.step("change something in Edit profile"):
            await self.tab("Account")
            await self.tap("Edit profile")
            await p.get_by_text("Looking for", exact=True).locator("visible=true").last.click()
            await p.wait_for_timeout(500)
            opt = p.get_by_text("Friends", exact=True).locator("visible=true").last
            await opt.click()
            save = self.words("Save")
            if await save.count():
                await save.click()
            await p.wait_for_timeout(1200)
            await p.reload()
            await expect(self.words("Friends")).to_be_visible(timeout=20000)
            await self.reopen()
        if self.i % 3 == 0:
            async with self.step("switch to dark"):
                await self.tab("Account")
                await p.get_by_role("radio", name=plain("Dark")).last.click()
                await p.wait_for_timeout(1200)
                if self.i == 0:
                    await self.shot("dark account")

    async def goodbye(self):
        p, how = self.page, self.i % 5
        if how in (1, 2, 3) and self.wrote:
            async with self.step({1: "report and block", 2: "unmatch", 3: "block"}[how]):
                await self.tab("Chats")
                if not await self.there(p.get_by_role("button", name=re.compile("^Open your chat with ")).locator("visible=true").first, 5000):
                    raise Skip("everyone they matched had already left")
                await self.open_chat()
                who = self.partner
                await p.get_by_label(re.compile("^Unmatch, block or report")).last.click()
                if how == 1:
                    await self.words("Report").click()
                    await self.words("Fake profile").click()
                    await self.words("Send report and block").click()
                elif how == 2:
                    await self.words("Unmatch").click()
                    await self.words("Yes, unmatch").click()
                else:
                    await self.words("Block").click()
                    await self.words("Yes, block them").click()
                await self.words(re.compile("^(You unmatched|.* is blocked|.*[Rr]eport)")).wait_for()
                await self.reopen("/chats")
                await p.wait_for_timeout(2500)
                await p.goto(self.chat_url)          # the old chat must not open again
                await self.words("This conversation has ended.").wait_for()
                if how != 2:
                    await p.goto(APP + "/blocked")
                    await self.words(who).wait_for()
        if how == 4:
            async with self.step("delete the account"):
                await self.tab("Account")
                await self.words("Delete account").click()
                await p.get_by_role("textbox", name="Mobile number, +91").wait_for(timeout=30000)
                self.deleted = True
            async with self.step("the deleted number starts fresh"):
                await self.sign_in()
                await p.get_by_label("First name").wait_for(timeout=20000)
        if how == 0:
            async with self.step("sign out and back in"):
                await self.tab("Account")
                await self.words("Sign out").click()
                await self.sign_in()
                await self.el("tab", "Account").wait_for(timeout=30000)
                await self.reopen()
                last = random.Random(self.phone + "s").sample(SAYS, 7)[-1]
                await self.words(last).wait_for()      # their bestie chat came back with them


async def visit(me, browser, gate, ends):
    p = None
    try:
        await asyncio.sleep(me.i * 1.5)
        k = me.i % 15
        async with me.step("open the app", must=True):
            await me.start(browser)
            p = me.page
            await p.goto(APP)
            await p.get_by_role("textbox", name="Mobile number, +91").wait_for(timeout=45000)
        async with me.step("sign in with a number", must=True):
            await me.sign_in(wrong_code=k == 1)
        async with me.step("name, invite code and the two ticks", must=True):
            await me.details(bad_invite=k == 2)
            await p.wait_for_url("**/basics")
        async with me.step("all sign-up questions", must=True):
            await me.basics(reload_at="Do you want children?" if k == 3 else None, too_young=k == 4)
        async with me.step("add a photo", must=True):
            await me.photo()
        async with me.step("the three intro pictures", must=True):
            await me.tap("Start", timeout=30000)
        async with me.step("swiping 'your type'"):
            await me.swiping()
        async with me.step("the bestie chat is open", must=True):
            if not await me.there(p.get_by_label("Message to your bestie").locator("visible=true"), 6000):
                await p.goto(APP)
                if await me.there(me.el("button", "Do it later"), 5000):
                    await me.tap("Do it later")
            await p.get_by_label("Message to your bestie").locator("visible=true").wait_for()
            await me.tidy()
        async with me.step("text the bestie seven times"):
            await me.bestie()
        async with me.step("send the bestie a sticker"):
            await me.sticker()
        async with me.step("tonight's question"):
            await me.tonight()
        async with me.step("the chat is still there after reopening"):
            await me.reopen()
            last = random.Random(me.phone + "s").sample(SAYS, 7)[-1]
            await me.words(last).wait_for()
        met = False
        async with me.step("meet someone"):
            if k in (5, 6):      # they never finished the photos: nobody is introduced yet, and the app says why
                await me.tab("Matches")
                await expect(me.words("Swipe")).to_be_visible()
                raise Skip("swiping not finished, and Matches says so")
            await me.meet(ends - 530)
            met = True
        if met:
            async with me.step("go through the chats"):
                await me.chats(ends - 420)
            for name, seen in (("answer the shared question", me.asked), ("write to a match", me.wrote), ("a match's message arrives", me.got)):
                me.note(name, "ok" if seen else "skipped", f"{len(seen)} chats")
            if k in (0, 9, 13):
                async with me.step("a cruel message gets a warning"):
                    if not me.wrote:
                        raise Skip("no open chat")
                    await me.cruel()
        async with me.step("back to the main screen", must=True):
            await me.reopen()
        await me.look_around()
        gate["in"] += 1
        while gate["in"] < gate["of"] and time.time() < ends - 380:   # nobody leaves mid-chat
            await asyncio.sleep(2)
        async with gate["door"]:          # one at a time, so nobody leaves the person who is leaving
            await me.goodbye()
    except Exception as e:  # noqa: BLE001 -- a step they can't go on without
        me.note("could not go on", "FAIL", re.sub(r"\s+", " ", str(e)))
        gate["of"] -= 1
    finally:
        try:
            if p and me.i < 2:
                await me.shot("at the end")
            await me.ctx.close()
        except Exception:  # noqa: BLE001
            pass


async def main():
    crowd = people(300)
    a = (SHARD * N) % 300
    mine = [Person(i, w) for i, w in enumerate((crowd + crowd)[a:a + N])]
    minutes = float(os.environ.get("MINUTES", "22"))
    ends, gate = time.time() + minutes * 60, {"in": 0, "of": N, "door": asyncio.Lock()}
    async with async_playwright() as pw:
        b = await pw.chromium.launch(channel="chrome")
        done, late = await asyncio.wait([asyncio.create_task(visit(m, b, gate, ends)) for m in mine], timeout=minutes * 60 + 120)
        for t in late:
            t.cancel()
    rows = [{"shard": SHARD, "i": m.i, **{k: m.who[k] for k in ("name", "age", "gender")}, "steps": m.steps, "problems": m.problems} for m in mine]
    (OUT / "people.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(s["status"] == "ok" for m in mine for s in m.steps)
    bad = sum(s["status"] == "FAIL" for m in mine for s in m.steps)
    print(f"RESULT group {SHARD}: {len(mine)} people, {ok} steps ok, {bad} failed, {len(late)} unfinished")


asyncio.run(main())
