"""Counts what worked and what failed over all groups of a use_app run: python tally.py runs/<id>"""
import collections
import glob
import json
import re
import sys

people = [p for f in glob.glob(f"{sys.argv[1]}/*/results/people.json") for p in json.load(open(f, encoding="utf-8"))]
steps, why = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
kinds, who = collections.Counter(), collections.defaultdict(set)
for p in people:
    for s in p["steps"]:
        steps[s["step"]][s["status"]] += 1
        if s["status"] != "ok":
            why[s["step"]][s["status"] + ": " + re.sub(r"\d+", "#", s["detail"])[:230]] += 1
    for x in p["problems"]:
        k = f"{x['kind']} | {re.sub(r'[0-9]+', '#', x['text'])[:200]}"
        kinds[k] += 1
        who[k].add((p["shard"], p["i"]))
print(len(people), "people,", sum(not any(s["status"] == "FAIL" for s in p["steps"]) for p in people), "with nothing failed")
for name, c in steps.items():
    print(f"{c['ok']:4} ok {c['FAIL']:4} fail {c['skipped']:4} skip  {name}")
    for w, n in why[name].most_common(4):
        print(f"          {n}x {w}")
print("\nproblems seen (times, people):")
for k, n in kinds.most_common(40):
    print(f"{n:5} {len(who[k]):4}  {k}")
