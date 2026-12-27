"""An empty private server with one invite code per made-up person. Run from server/."""
import os
import sys

assert os.environ["XUPID_ENV"] == "dev"
sys.path.insert(0, os.getcwd())
from app import db, repository as repo  # noqa: E402

db.init_db()
for i in range(int(sys.argv[1])):
    repo.create_invite(f"CROWD{i:03d}", "crowd")
if os.environ.get("COACH_OFF"):   # as on the live server
    repo.save_feature_flag("dating_coach", enabled=False, percent=0, accounts=[], min_version="", platforms=[], cities=[],
                           admin_id=None, description="")
print("invites ready")
