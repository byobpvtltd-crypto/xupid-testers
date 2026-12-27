#!/usr/bin/env python3
"""Drives MiroShark (a MiroFish version): made-up people discuss five dating apps, then each picks one.
Before the talk they choose blind (no names); after it, with names. The app order is shuffled per person.
The money never runs out halfway: the final answers' share is set aside first, and when the talk has used
the rest, the round in progress finishes and everyone gives their final answer."""
import collections
import concurrent.futures
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from people import APPS, people, seed_doc  # noqa: E402

BASE, OUT = "http://localhost:5001", Path("results")
KEY = os.environ.get("LLM_API_KEY", "")
N, ROUNDS = int(os.environ.get("PEOPLE") or 100), int(os.environ.get("ROUNDS") or 72)
SPARE = .10                                                 # never planned for
FINAL_EACH = float(os.environ.get("FINAL_EACH") or .004)    # set aside per person for the last question
SIMS = Path("miroshark/backend/uploads/simulations")
ASK = ("Answer honestly as yourself, from your own situation and tastes. It is fine to prefer what you already use, or none. "
       "Reply with JSON only: {\"first\": \"<one option, or none>\", \"score\": {\"<option>\": <0-10 for each>}, "
       "\"why\": \"<one sentence>\", \"xupid_try\": \"yes|maybe|no\", \"xupid_worry\": \"<few words>\"}")


def http(url, body=None, headers=None, timeout=120):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{url.split('?')[0]} -> {e.code} {e.read()[:300]!r}") from None


def api(path, body=None, **kw):
    kw["headers"] = {**kw.get("headers", {}), "x-miroshark-internal-key": os.environ.get("MIROSHARK_INTERNAL_KEY", "")}
    r = http(BASE + path, body, **kw)
    if not r.get("success"):
        raise RuntimeError(f"{path}: {str(r)[:300]}")
    return r["data"]


def key():
    return http("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {KEY}"})["data"]


def spent(note):
    k = key()
    left = k["limit"] - k["usage"]
    print(f"{note}: ${k['usage'] - START:.3f} spent in this run, ${left:.3f} left on the key", flush=True)
    return left


def save(name, data):
    (OUT / name).write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def parse(text, names):
    """{"first", "score", ...} from a reply, with blind letters turned back into names. None if unusable."""
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        a = json.loads(m.group(0))
    except (AttributeError, json.JSONDecodeError):
        return None
    find = {k.lower(): v for k, v in names.items()}
    clean = lambda s: find.get(re.sub(r"^(app|option)\s+", "", str(s).strip().lower()))  # noqa: E731
    a["first"] = clean(a.get("first")) or ("none" if "none" in str(a.get("first")).lower() else None)
    score = a.get("score") if isinstance(a.get("score"), dict) else {}
    a["score"] = {clean(k): v for k, v in score.items() if clean(k) and isinstance(v, (int, float))}
    return a if a["first"] else None


def choices(p, named, salt=""):
    """The five apps in this person's own order: (label -> app, question)."""
    order = random.Random(p["name"] + salt).sample(list(APPS), len(APPS))
    if named:
        names, listed = {a: a for a in order}, "\n\n".join(APPS[a] for a in order)
        ask = ASK
    else:       # names are taken out, so nobody picks by brand
        names = dict(zip("ABCDE", order))
        listed = "\n\n".join(f"App {c}: {APPS[a].replace(a, 'This app')}" for c, a in names.items())
        x = next(c for c, a in names.items() if a == "Xupid")
        ask = ASK.replace("xupid_try", "try").replace("xupid_worry", "worry") + f' "try" and "worry" are about app {x}.'
    return names, f"Five dating apps:\n\n{listed}\n\nWhich would you use first? Options: {', '.join(names)} or none. {ask}"


def choose(p, named):
    names, question = choices(p, named)
    r = http("https://openrouter.ai/api/v1/chat/completions",
             {"model": os.environ["WONDERWALL_MODEL_NAME"], "max_tokens": 500, "reasoning": {"enabled": False},
              "messages": [{"role": "system", "content": f"You are this person: {p['text']}"}, {"role": "user", "content": question}]},
             {"Authorization": f"Bearer {KEY}"})
    a = parse(r["choices"][0]["message"]["content"], names)
    if a and not named:
        a["xupid_try"], a["xupid_worry"] = a.pop("try", ""), a.pop("worry", "")
    return a


def poll(path, task, done=("completed", "ready"), minutes=60):
    for _ in range(minutes * 6):
        time.sleep(10)
        d = api(path, {"task_id": task["task_id"], "simulation_id": task.get("simulation_id")}) if path.endswith("status") else api(f"{path}/{task['task_id']}")
        if d.get("status") in done:
            return d
        if d.get("status") == "failed":
            raise RuntimeError(f"{path} failed: {str(d)[:400]}")
    raise RuntimeError(f"{path}: too slow")


def table(title, answers):
    n = len(answers)
    lines = [f"\n## {title} ({n} answers)", ""]
    first = collections.Counter(a["first"] for a in answers)
    for app in [*APPS, "none"]:
        s = [a["score"][app] for a in answers if app in a["score"]]
        lines.append(f"- {app}: first choice {first[app]} ({100 * first[app] / max(n, 1):.0f}%)" + (f", average score {sum(s) / len(s):.1f}" if s else ""))
    tries = collections.Counter(str(a.get("xupid_try", "")).lower() for a in answers)
    return "\n".join([*lines, f"- would try Xupid: yes {tries['yes']}, maybe {tries['maybe']}, no {tries['no']}"])


def main():
    global START
    OUT.mkdir(exist_ok=True)
    k = key()
    if not k.get("limit") or k["limit"] > 2.01:   # never run on a key that could spend more
        sys.exit("The key must have its own limit of $2 or less")
    START = k["usage"]
    crowd = people(N)
    doc = seed_doc(crowd)
    save("people.json", crowd), save("seed.md", doc)

    def ask_all(named):
        def safe(p):
            for _ in range(2):
                try:
                    a = choose(p, named)
                except Exception:   # noqa: BLE001 - one missing answer is counted, not fatal
                    a = None
                if a:
                    return {"name": p["name"], **a}
            return None
        with concurrent.futures.ThreadPoolExecutor(24) as pool:
            return [a for a in pool.map(safe, crowd) if a]
    blind, before = ask_all(False), ask_all(True)
    save("blind.json", blind), save("before.json", before)
    summary = (f"# {N} made-up people, up to {ROUNDS} rounds of talk\n" + table("Names hidden, before talking", blind)
               + "\n" + table("Names shown, before talking", before))
    save("summary.md", summary)
    spent(f"first choices, {len(blind)} and {len(before)} answers")
    if min(len(blind), len(before)) < N * .7:
        raise RuntimeError("too few usable answers, so the talk was not started")

    want = ("Simulate how single young people in Pune discuss which dating app to use: Tinder, Bumble, Hinge, Aisle or Xupid. Every named single person in the "
            "document is one participant with their own situation, tastes and doubts. Entity types must include SinglePerson for these people. Do not favour any app.")
    mark = "----crowd"
    parts = [f'--{mark}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n' for n, v in (("simulation_requirement", want), ("project_name", "Dating apps in Pune"))]
    parts.append(f'--{mark}\r\nContent-Disposition: form-data; name="files"; filename="seed.md"\r\nContent-Type: text/markdown\r\n\r\n{doc}\r\n--{mark}--\r\n')
    project = api("/api/graph/ontology/generate", "".join(parts).encode(), headers={"Content-Type": f"multipart/form-data; boundary={mark}"}, timeout=600)
    pid = project["project_id"]
    poll("/api/graph/task", api("/api/graph/build", {"project_id": pid, "chunk_size": 700, "chunk_overlap": 0}))
    graph = api(f"/api/graph/project/{pid}")["graph_id"]
    spent("map of people and apps")

    known = {p["name"].lower() for p in crowd}
    found = api(f"/api/simulation/entities/{graph}?enrich=false")["entities"]
    types = collections.Counter(next((la for la in e["labels"] if la not in ("Entity", "Node")), "") for e in found if e["name"].lower() in known)
    print(f"{sum(types.values())} of {N} people found, as {dict(types)}", flush=True)
    if sum(types.values()) < N * .6:
        raise RuntimeError("too few of the people were recognised")
    sim = api("/api/simulation/create", {"project_id": pid, "graph_id": graph, "enable_twitter": False, "enable_reddit": True, "enable_polymarket": False})["simulation_id"]
    prep = api("/api/simulation/prepare", {"simulation_id": sim, "entity_types": [t for t in types if t], "use_llm_for_profiles": False, "parallel_profile_count": 10})
    if prep.get("task_id"):
        poll("/api/simulation/prepare/status", {"task_id": prep["task_id"], "simulation_id": sim})
    spent("personalities")
    profiles = api(f"/api/simulation/{sim}/profiles?platform=reddit")
    profiles = profiles.get("profiles", profiles) if isinstance(profiles, dict) else profiles
    save("profiles.json", profiles)

    # Same chance to speak for everyone, and neutral opening posts instead of ones the AI invents.
    folder = SIMS / sim
    # The tool rewrites people (other cities, jobs and moods): put ours back, word for word.
    ours = {p["name"].lower(): p for p in crowd}
    for f in profiles:
        p = ours.get(f["name"].lower())
        if p:
            f.update(persona=p["text"], bio=p["text"], age=p["age"], gender={"woman": "female", "man": "male"}[p["gender"]],
                     country="India", profession=p["job"], interested_topics=["dating", "relationships"])
    (folder / "reddit_profiles.json").write_text(json.dumps(profiles, ensure_ascii=False), encoding="utf-8")
    save("profiles.json", profiles)
    config = json.loads((folder / "simulation_config.json").read_text(encoding="utf-8"))
    each = max(3, len(profiles) // 4)
    config["time_config"].update(total_simulation_hours=72, minutes_per_round=60, agents_per_hour_min=each, agents_per_hour_max=each,
                                 peak_activity_multiplier=1, off_peak_activity_multiplier=1)
    for c in config["agent_configs"]:
        c.update(active_hours=list(range(24)), activity_level=.8, stance="neutral", sentiment_bias=0)
    intro = "\n\n".join(random.Random(5).sample(list(APPS.values()), len(APPS)))
    posts = [f"Five dating apps you can use in Pune:\n\n{intro}\n\nWhich would you use, and why? Or none?",
             "What matters most to you when you choose a dating app, and which one gives you that?",
             "Has anyone in Pune changed dating apps, or would you? What would make you try a different one, or stay?"]
    config["event_config"]["initial_posts"] = [{"poster_agent_id": c["agent_id"], "content": t} for c, t in zip(config["agent_configs"], posts)]
    (folder / "simulation_config.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

    keep = SPARE + FINAL_EACH * len(profiles)
    print(f"${keep:.2f} set aside for the final answers", flush=True)
    api("/api/simulation/start", {"simulation_id": sim, "platform": "reddit", "max_rounds": ROUNDS})
    began, ended = time.time(), False
    while True:
        time.sleep(10)
        state = json.loads((folder / "env_status.json").read_text() or "{}") if (folder / "env_status.json").exists() else {}
        rounds = (folder / "rounds_done").read_text() if (folder / "rounds_done").exists() else "0"
        if state.get("status") == "alive":
            break
        if state.get("status") == "stopped" or (not state and time.time() - began > 900):
            raise RuntimeError("the talk did not run: see simulation.log")
        if not ended and (spent(f"round {rounds}") < keep or time.time() - began > 4 * 3600):
            (folder / "finish_talk").touch()    # the loop reads this between rounds
            ended = True
            print("the talk's share is used: finishing this round, then the final answers", flush=True)
    rounds = int(rounds) + (not ended)
    summary = summary.replace(f"up to {ROUNDS} rounds", f"{rounds} rounds")
    time.sleep(45)      # the key's spending figure lags a little
    spent(f"the talk, {rounds} rounds")

    agents = list({p["name"].lower(): (i, p) for i, p in enumerate(profiles) if p.get("name", "").lower() in known}.values())
    after = []
    for i in range(0, len(agents), 20):
        part = {str(n): p["name"] for n, p in agents[i:i + 20]}
        asks = []
        for aid, name in part.items():
            asks.append({"agent_id": int(aid), "platform": "reddit",
                         "prompt": "You have now read and talked about this with others. " + choices(ours[name.lower()], True, "2")[1]})
        r = api("/api/simulation/interview/batch", {"simulation_id": sim, "interviews": asks, "platform": "reddit", "timeout": 400}, timeout=450)
        for v in ((r.get("result") or {}).get("results") or {}).values():
            text = v.get("response")
            a = parse(text if isinstance(text, str) else json.dumps(text), {x: x for x in APPS})
            if a:
                after.append({"name": part.get(str(v["agent_id"])), **a})
        save("after.json", after)
    save("summary.md", summary + "\n" + table("Names shown, after talking", after))
    spent(f"final choice, {len(after)} answers")


def check():
    """Starts everything but spends nothing: the talk needs a real key, the parts around it do not."""
    crowd = people(N)
    assert len(seed_doc(crowd)) > 1000 and len(APPS) == 5
    print("database and API:", "ok" if api("/api/simulation/list") is not None else "no answer")


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(check())
    try:
        main()
    except Exception as e:   # noqa: BLE001 - what there is so far is still kept
        print(f"STOPPED: {e}", flush=True)
        sys.exit(1)
