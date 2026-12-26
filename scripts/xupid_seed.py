"""The made-up members for a test, on top of the app's own scripts/seed_dev.py. Run from server/.
Everyone has agreed to AI (without it nobody is matched), then Priya's yes is taken back, so
her first sign-in shows the page that asks for it. Adds the invite codes for new people."""
import asyncio
import os
import runpy
import sys
import traceback

CODES = ("XUPIDTEST1", "XUPIDTEST2", "XUPIDTEST3")
PRIYA = "9000001001"

assert os.environ["XUPID_ENV"] == "dev"
sys.path.insert(0, os.getcwd())
from app import repository as repo  # noqa: E402
from app import db  # noqa: E402

repo.create_user.__kwdefaults__["ai_consent"] = True
sys.argv = ["seed_dev.py"]
try:
    runpy.run_path("scripts/seed_dev.py", run_name="__main__")
except SystemExit:
    pass
except Exception:  # noqa: BLE001 -- its last step (sample chat lines) may refuse; the members exist by then
    traceback.print_exc()
for code in CODES:
    repo.create_invite(code, "test")
from app.connections import pairq  # noqa: E402

with db.get_conn() as conn:   # Rohan has answered their shared question: Priya's answer opens the chat
    cid = conn.execute("SELECT id FROM connections").fetchone()[0]
    ids = {r[1]: r[0] for r in conn.execute("SELECT id, name FROM users WHERE name IN ('Priya', 'Rohan')")}
if pairq.pending(cid):   # newer app versions answer it for both in seed_dev.py
    asyncio.run(pairq.prepare(cid, ids["Priya"]))
    said = pairq.answer(cid, ids["Rohan"], ids["Priya"], "chai, because my nani made it with ginger every rainy evening")
    assert not any(said.get(k) for k in ("too_short", "refused", "needs_confirm")), said
with db.get_conn() as conn:
    n = conn.execute("UPDATE users SET ai_consent_at = NULL WHERE phone LIKE ?", (f"%{PRIYA}",)).rowcount
    pairs = conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0]
print(f"Test members ready: {n} without a yes to AI, {pairs} open chats")
if os.environ.get("ONLY") == "store":
    from pathlib import Path
    sys.path.insert(0, os.environ.get("STORE_SCRIPTS") or str(Path(__file__).resolve().parent))
    import xupid_store
    xupid_store.dress()
