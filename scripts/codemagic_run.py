"""Runs the iOS personas on Codemagic (see .github/workflows/codemagic-testers.yml).
Keys go only into Codemagic's encrypted variable group; nothing secret is printed."""
import json, os, subprocess, sys, time, urllib.request, urllib.error

API = "https://codemagic.io/api/v3"
LEGACY = "https://api.codemagic.io"
TOKEN = os.environ["CM_TOKEN"]


def call(method, url, body=None):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"x-auth-token": TOKEN, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url.split('?')[0]} -> {e.code}: {e.read()[:300]!r}")


def names(var):
    return [k for k in os.environ.get(var, "").split(",") if k]


def app_id():
    repo = os.environ["REPO"]
    apps = call("GET", f"{API}/user/apps").get("data", [])
    for a in apps:
        if a.get("name") == repo.split("/")[1] and not a.get("archived"):
            return a["id"]
    made = call("POST", f"{LEGACY}/apps", {"repositoryUrl": f"https://github.com/{repo}.git"})
    print("Added the repo to Codemagic")
    return made["_id"]


def fill_group(app):
    groups = call("GET", f"{API}/apps/{app}/variable-groups").get("data", [])
    for g in groups:
        if g["name"] == "testers":
            call("DELETE", f"{API}/variable-groups/{g['id']}")
    g = call("POST", f"{API}/apps/{app}/variable-groups", {"name": "testers"})["data"]
    call("POST", f"{API}/variable-groups/{g['id']}/variables", {"secure": True, "variables": [
        {"name": "LLM_API_KEY", "value": os.environ["LLM_API_KEY"]},
        {"name": "TEST_ACCOUNT", "value": os.environ["TEST_ACCOUNT"]},
        *({"name": k, "value": os.environ[k]} for k in names("EXTRA_KEYS"))]})
    print("Keys stored in Codemagic (encrypted group 'testers')")


def rows():
    out = subprocess.run([sys.executable, "scripts/matrix.py"], env={**os.environ, "PLATFORM": "ios"},
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out.split("=", 1)[1])


def main():
    app = app_id()
    fill_group(app)
    common = {k: os.environ.get(k, "") for k in ("IOS_BUILD_URL", "APP_ID", "BRIEF", "MODEL", "LLM_BASE_URL", "BLOCK_HOSTS", *names("EXTRA_VARS"))}
    builds = {}
    if os.environ.get("ONE_BUILD"):   # every persona on one Mac, one after the other
        jobs = [("xupid", {**common, "ROWS": json.dumps(rows())})]
    else:
        jobs = [(r["persona"], {**common, "PERSONA": r["persona"], "SIMULATOR": r["simulator"], "IOS_MAJOR": r["ios"],
                 "TEXT_SIZE": r["text_size"], "THEME": r["theme"], "LOCALE": r["locale"], "GEO": r["geo"],
                 "INCREASE_CONTRAST": r["increase_contrast"], "REDUCE_MOTION": r["reduce_motion"],
                 "COLOR_FILTER": r["color_filter"]}) for r in rows()]
    for name, v in jobs:
        b = call("POST", f"{API}/apps/{app}/builds", {"workflow_id": os.environ.get("WORKFLOW_ID", "ios-testers"), "branch": os.environ["BRANCH"],
                                                       "environment": {"variables": v, "groups": ["testers"]}})
        bid = (b.get("data") or b).get("id") or (b.get("data") or b).get("build_id") or b.get("buildId")
        builds[name] = bid
        print(f"{name}: https://codemagic.io/app/{app}/build/{bid}")
    os.makedirs("cm-results", exist_ok=True)
    pending, seen = dict(builds), {}
    while pending:
        time.sleep(60)
        for p, bid in list(pending.items()):
            d = call("GET", f"{API}/builds/{bid}")
            d = d.get("data") or d
            st = d.get("status")
            if seen.get(p) != st:
                seen[p] = st
                print(f"{p}: {st}")
            if st in ("finished", "failed", "canceled", "timeout", "skipped"):
                print(f"{p}: {st}")
                for a in d.get("artifacts") or []:
                    url, name = a.get("short_lived_download_url"), a.get("name", "")
                    if url and name.startswith("results-") and name.endswith(".zip") and "/" not in name:
                        # a signed link: the API token is not sent to it
                        with urllib.request.urlopen(url, timeout=300) as r, open(f"cm-results/{name}", "wb") as f:
                            f.write(r.read())
                        print(f"  saved {name}")
                del pending[p]


if __name__ == "__main__":
    main()
