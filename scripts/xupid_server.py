"""Xupid's own backend on the test Mac, with made-up members only: nothing here reaches the
live server. Run from the server/ folder of the app's source.
  python xupid_server.py api | worker
Settings follow the live server (invite codes, no city limits). Every login code is 777777,
only in this script. The 10 PM question opens at noon so testers always find it."""
import asyncio
import os
import runpy
import sys
from types import SimpleNamespace

DATA = os.environ["XUPID_TEST_DATA"]
os.makedirs(os.path.join(DATA, "uploads"), exist_ok=True)
for name in ("TEST_ACCOUNT", "GH_TOKEN", "BUNDLE_PASS"):   # not the backend's business
    os.environ.pop(name, None)
os.environ.update({
    "XUPID_ENV": "dev", "XUPID_DB": os.path.join(DATA, "xupid.db"),
    "UPLOAD_DIR": os.path.join(DATA, "uploads"), "PUBLIC_BASE_URL": "http://localhost:8000",
    "SMS_BACKEND": "console", "EMAIL_BACKEND": "console",
    "SIGNUP_MODE": "invite", "LAUNCH_CITIES": "", "LAUNCH_AREAS": "[]", "LOCATION_REQUIRED": "false",
    "PHOTO_REVEAL": "match", "NIGHTLY_HOUR": "12",
    "LLM_BASE_URL": "https://openrouter.ai/api/v1",
    "LLM_MODEL": "deepseek/deepseek-v4.1-flash-1017", "LLM_MODEL_EXTRACT": "tencent/hy4-flash",
    "LLM_MODEL_CHAT": "meta/muse-ember-1.1", "LLM_MODEL_BRIEF": "deepseek/deepseek-v4.1-flash-1017",
    "LLM_MODEL_JUDGE": "deepseek/deepseek-v4.1-flash-1017", "LLM_MODEL_JUDGE_ALT": "tencent/hy4-flash",
    "LLM_REASONING_EXTRACT": "none", "LLM_REASONING_CHAT": "minimal", "LLM_MAX_TOKENS_CHAT": "1500",
    "LLM_REASONING_BRIEF": "none", "LLM_REASONING_JUDGE": "low", "LLM_BUDGET_USD": "3",
})
if os.environ.get("SCRIPTED"):   # scripts/xupid_relay.py answers: no outside call
    os.environ.update({"LLM_BASE_URL": "http://127.0.0.1:8099/v1", "LLM_API_KEY": "none"})
sys.path.insert(0, os.getcwd())

if sys.argv[1:] == ["worker"]:
    runpy.run_module("app.workers.match_worker", run_name="__main__")
    sys.exit(0)

from app import config, phone  # noqa: E402
from app.main import app  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

assert config.SMS_BACKEND == "console" and not config.IS_PROD
phone.secrets = SimpleNamespace(randbelow=lambda _n: 777777)
for sub in ("taste", "legal"):
    app.mount(f"/{sub}", StaticFiles(directory=os.path.join("..", "client", "public", sub)), name=sub)



PUNE = [{"city": "Pune", "state": "Maharashtra", "lat": 18.5204, "lng": 73.8567, "radius_km": 100.0}]


async def like_the_real_one(scope, receive, send):
    """While the file "pune" is there, Xupid is open only within 100 km of Pune. While the file "slow" is there, answers take as long as from a phone far away: on this
    Mac they come at once, which hides screens that go wrong while waiting."""
    only = os.path.exists(os.path.join(DATA, "pune"))
    config.LOCATION_REQUIRED, config.LAUNCH_AREAS = only, PUNE if only else []
    if scope["type"] == "http" and scope["path"].startswith("/api/") and os.path.exists(os.path.join(DATA, "slow")):
        await asyncio.sleep(.7)
    if (scope["type"] == "http" and scope["method"] == "POST" and os.path.exists(os.path.join(DATA, "fail"))
            and scope["path"].startswith("/api/connections/") and scope["path"].endswith("/messages")):
        # while the file "fail" is there, a message to a match can't be sent
        await send({"type": "http.response.start", "status": 503, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b'{"detail":"Test: not sent."}'})
        return
    await app(scope, receive, send)

import uvicorn  # noqa: E402
uvicorn.run(like_the_real_one, host="127.0.0.1", port=8000)
