#!/usr/bin/env python3
"""Lets the talk end between rounds, so the final questions always get asked."""
import sys
from pathlib import Path

f = Path(sys.argv[1]) / "backend/scripts/run_reddit_simulation.py"
s = f.read_text(encoding="utf-8")
old = "        for round_num in range(total_rounds):\n"
assert s.count(old) == 1, "MiroShark changed: check the round loop"
f.write_text(s.replace(old, old + '''            with open(os.path.join(self.simulation_dir, "rounds_done"), "w") as done:
                done.write(str(round_num))
            if round_num and os.path.exists(os.path.join(self.simulation_dir, "finish_talk")):
                break
'''), encoding="utf-8")
