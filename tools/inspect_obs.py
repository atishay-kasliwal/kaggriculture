"""Dump raw observations for a few steps to understand the environment shape."""
import json
import sys

sys.path.insert(0, "my_agents")
from kaggle_environments import make


def probe_agent(obs):
    if obs.get("step", 0) in (0, 1, 24, 25):
        print(f"--- step {obs.get('step')} (day={obs.get('day')} hour={obs.get('hour')}) ---")
        print(json.dumps(obs, indent=2, default=str)[:3000])
    return {"farmer": ["PASS"], "hands": [], "market": []}


env = make("kaggriculture", configuration={"episodeSteps": 48}, debug=True)
env.run([probe_agent, "pass"])

final = env.steps[-1]
for i, s in enumerate(final):
    print(f"Player {i}: reward={s.reward}, status={s.status}")
