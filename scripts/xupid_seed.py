"""The made-up members for a test, on top of the app's own scripts/seed_dev.py. Run from server/.
Everyone has agreed to AI (without it nobody is matched), then Priya's yes is taken back, so
her first sign-in shows the page that asks for it. Adds the invite codes for new people."""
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
with db.get_conn() as conn:
    n = conn.execute("UPDATE users SET ai_consent_at = NULL WHERE phone LIKE ?", (f"%{PRIYA}",)).rowcount
    pairs = conn.execute("SELECT COUNT(*) FROM connections").fetchone()[0]
print(f"Test members ready: {n} without a yes to AI, {pairs} open chats")
