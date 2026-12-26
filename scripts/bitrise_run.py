"""Starts bitrise.yml's xupid-walk, waits for it and saves its encrypted results in cm-results/.
Env: BITRISE_API_TOKEN, REPO, BRANCH, PERSONAS, GH_TOKEN, BUNDLE_PASS, BUNDLE_URL.
Public log: statuses only."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.bitrise.io/v0.1"
STATUS = {0: "running", 1: "finished", 2: "failed", 3: "aborted", 4: "aborted"}


def call(method, path, body=None):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": os.environ["BITRISE_API_TOKEN"], "Content-Type": "application/json"})
    for left in (3, 2, 1, 0):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            if method == "GET" and e.code >= 500 and left:
                time.sleep(20)
                continue
            sys.exit(f"{method} {path.split('?')[0]} -> {e.code}: {e.read()[:300]!r}")
        except urllib.error.URLError as e:
            if method != "GET" or not left:   # a build must not be started twice
                sys.exit(f"{method} {path} -> {e.reason}")
            time.sleep(20)


def pick(apps, repo):
    """This repo's app. A public one shows its log, with this run's password, to anyone."""
    mine = [a for a in apps if (a.get("repo_url") or "").removesuffix(".git").replace(":", "/").lower().endswith("/" + repo.lower())]
    if not mine:
        sys.exit("This repo isn't on Bitrise yet: add it there first")
    if mine[0].get("is_public") is not False:
        sys.exit("The app is public on Bitrise: make it private first")
    return mine[0]["slug"]


def stop(build):
    """Cancelling on GitHub leaves Bitrise's Mac working, so tell Bitrise too. Only this repo's build."""
    app = pick(call("GET", "/apps?limit=50")["data"], os.environ["REPO"])
    st = call("GET", f"/apps/{app}/builds/{build}")["data"]["status"]
    if st == 0:
        call("POST", f"/apps/{app}/builds/{build}/abort", {"abort_reason": "cancelled on GitHub", "skip_notifications": True})
    print("stopped" if st == 0 else f"already {STATUS.get(st, st)}")


def main():
    app = pick(call("GET", "/apps?limit=50")["data"], os.environ["REPO"])
    out = subprocess.run([sys.executable, "scripts/matrix.py"], env={**os.environ, "PLATFORM": "ios"},
                         capture_output=True, text=True, check=True).stdout
    rows = out.strip().split("=", 1)[1]
    env = {"ROWS": rows, "ONLY": os.environ.get("ONLY", ""), **{k: os.environ[k] for k in ("GH_TOKEN", "BUNDLE_PASS", "BUNDLE_URL")}}
    made = call("POST", f"/apps/{app}/builds", {"hook_info": {"type": "bitrise"}, "build_params": {
        "branch": os.environ["BRANCH"], "workflow_id": "xupid-walk",
        "environments": [{"mapped_to": k, "value": v, "is_expand": False} for k, v in env.items()]}})
    build = made["build_slug"]
    print(f"Started: https://app.bitrise.io/build/{build}", flush=True)
    with open("bitrise_build.txt", "w") as f:
        f.write(build)
    seen = None
    while True:
        time.sleep(45)
        now = call("GET", f"/apps/{app}/builds/{build}")["data"]
        st = now["status"]
        if st != seen:
            print(STATUS.get(st, st), now.get("abort_reason") or "", flush=True)
            seen = st
        if st:
            break
    os.makedirs("cm-results", exist_ok=True)
    for a in call("GET", f"/apps/{app}/builds/{build}/artifacts")["data"]:
        if a["title"] == "results-xupid.zip":
            url = call("GET", f"/apps/{app}/builds/{build}/artifacts/{a['slug']}")["data"]["expiring_download_url"]
            with urllib.request.urlopen(url, timeout=300) as r, open("cm-results/results-xupid.zip", "wb") as f:
                f.write(r.read())   # a signed link: the API token is not sent to it
            print("saved the results")
            return
    sys.exit("No results from Bitrise")


if __name__ == "__main__":
    stop(sys.argv[2]) if sys.argv[1:2] == ["stop"] else main()
