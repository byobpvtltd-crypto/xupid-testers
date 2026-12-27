#!/usr/bin/env python3
"""The made-up people go through the app's real screens, step by step, and give feedback. Pictures are sent once and reused (cached)."""
import base64
import concurrent.futures
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from people import people  # noqa: E402
from run import KEY, N, OUT, http, key, save  # noqa: E402

STEPS = json.loads(Path("screens/steps.json").read_text(encoding="utf-8"))
TASK = """You will be one ordinary person trying the dating app Xupid on your phone for the first time. A friend sent you an invite code. The pictures are the app's real screens in the order you meet them, in six steps.

Things to know: it is a test phone with sample members. In the real app every member's own photo fills the space where you see a coloured letter, so do not comment on the letters or on missing photos of members. Some screens are in the dark look, some in the light look; people choose. "Bestie" is an AI you text with; it looks for people for you.

Stay inside your person: their goal, habits, patience and worries. Two people like you can disagree completely. Use the whole 1 to 5 scale: 1 is delete it now, 3 is no strong feeling, 5 is tell friends about it. Talk only about what you can see, name the screen or words you mean, and do not invent features or bugs. If something is good, say so; if nothing bothers you in a step, say that.

Reply with JSON only:
{"steps": [six of {"step": 1-6, "do": "continue|hesitate|quit", "thought": "<max 14 words>"}],
 "liked": ["<up to 3, specific, max 14 words each>"], "disliked": ["<up to 3, specific, max 14 words each>"],
 "confusing": "<max 14 words, or none>", "missing": "<one thing you looked for and did not find, or none>",
 "fix_first": "<the one change you would ask for, max 18 words>",
 "rating": <1-5>, "open_next_week": "yes|maybe|no", "instead_of_current": "yes|alongside|no"}
Judge every step even if you would have quit earlier."""


def shared():
    parts = [{"type": "text", "text": TASK}]
    for s in STEPS:
        parts.append({"type": "text", "text": f"Step {s['step']}: {s['title']}"})
        for f in s["files"]:
            data = base64.b64encode(Path("screens", f).read_bytes()).decode()
            parts.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}})
    parts.append({"type": "text", "text": "Those were all the screens.", "cache_control": {"type": "ephemeral"}})
    return parts


def ask(p, screens):
    for _ in range(2):
        try:
            r = http("https://openrouter.ai/api/v1/chat/completions",
                     {"model": os.environ["FEEDBACK_MODEL"], "max_tokens": 1100, "reasoning": {"enabled": False}, "usage": {"include": True},
                      "provider": {"order": ["anthropic"]},   # one place, so the cached pictures are found again
                      "messages": [{"role": "user", "content": [*screens, {"type": "text", "text": f"You are: {p['text']}\nReply with the JSON only."}]}]},
                     {"Authorization": f"Bearer {KEY}"}, timeout=180)
            a = json.loads(re.search(r"\{.*\}", r["choices"][0]["message"]["content"], re.S).group(0))
            if len(a["steps"]) == 6 and a["rating"]:
                return {"name": p["name"], **a, "usage": r["usage"]}
        except Exception as e:   # noqa: BLE001 - counted, and shown without private details
            print("one answer failed:", type(e).__name__, str(e)[:200], flush=True)
    return None


def main():
    OUT.mkdir(exist_ok=True)
    k = key()
    if not k.get("limit") or k["limit"] > 2.01:
        sys.exit("The key must have its own limit of $2 or less")
    start, screens, crowd, answers = k["usage"], shared(), people(300)[:N], []
    first = ask(crowd[0], screens)      # stores the pictures before everyone else asks
    if not first:
        sys.exit("the first person got no answer")
    answers.append(first)
    size = 25
    for i in range(1, len(crowd), size):
        each = sum(a["usage"].get("cost", 0) for a in answers[1:]) / max(len(answers) - 1, 1) or .0015
        k = key()
        left = k["limit"] - k["usage"]
        if left < each * size * 1.5 + .01:
            print(f"ending here so nothing is cut off: ${left:.3f} left", flush=True)
            break
        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            answers += [a for a in pool.map(lambda p: ask(p, screens), crowd[i:i + size]) if a]
        save("feedback.json", answers)
    save("people.json", crowd), save("feedback.json", answers)
    cost = [a["usage"].get("cost", 0) for a in answers]
    time.sleep(20)
    k = key()
    print(f"{len(answers)} of {len(crowd)} answered, first ${cost[0]:.4f}, others ${sum(cost[1:]) / max(len(cost) - 1, 1):.5f} each, "
          f"${k['usage'] - start:.3f} spent, ${k['limit'] - k['usage']:.3f} left on the key", flush=True)
    print("usage of the last:", json.dumps({x: answers[-1]["usage"].get(x) for x in ("prompt_tokens", "completion_tokens", "prompt_tokens_details")}))


if __name__ == "__main__":
    main()
