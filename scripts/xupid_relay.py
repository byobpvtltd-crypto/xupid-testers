"""Stands in for the AI service on the test Mac when SCRIPTED is set: no outside call, no key,
no credit spent. The bestie gets a ready line; every other job gets {}."""
import itertools
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LINES = itertools.cycle(["ooh tell me more", "love that. what do you do on a slow sunday?", "haha okay noted",
                         "that says a lot about you. chai or coffee?", "fair. who's your go-to person?"])


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = next(LINES) if "muse" in str(body.get("model")) else "{}"
        if os.environ.get("RELAY_MATCH") and '"verdict"' in str(body["messages"][0].get("content")):   # the matchmaker says yes
            text = json.dumps({"verdict": "match", "score": 0.84, "confidence": 0.8, "reasoning": "You both love slow Sundays and good food.",
                               "shared_ground": ["Sunday food walks"], "friction": [], "opener": ""})
        elif os.environ.get("RELAY_MATCH") and '"observations"' in str(body["messages"][0].get("content")):   # every message says a lot
            text = json.dumps({"kind": "sincere", "safety": [], "observations": [
                {"dimension": d, "value": 0.85, "strength": 0.9, "feature": "habit", "basis": "episode", "rationale": "what they did"}
                for d in ("decision_making", "lifestyle", "relationships")]})
        out = json.dumps({"id": "x", "object": "chat.completion", "created": int(time.time()), "model": body.get("model"),
                          "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
                          "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8099), Relay).serve_forever()
