"""An empty private server with one invite code per made-up person. Run from server/."""
import os
import sys

assert os.environ["XUPID_ENV"] == "dev"
sys.path.insert(0, os.getcwd())
from app import db, repository as repo  # noqa: E402

db.init_db()
for i in range(int(sys.argv[1])):
    repo.create_invite(f"CROWD{i:03d}", "crowd")
print("invites ready")
