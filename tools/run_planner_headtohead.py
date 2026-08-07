"""Phase 5 success criteria: (1) the planner beats every single-crop Phase 1
agent head-to-head in a real env.run(), and (2) per-turn agent(obs) wall
time stays under the 1-second actTimeout, including replan turns.
"""
import sys
import time

sys.path.insert(0, ".")
from kaggle_environments import make
from planner.executor import make_planner_agent
from my_agents.single_crop_loop import make_agent as make_crop_agent
from my_agents.quadrant_crop import make_agent as make_quadrant_agent
from my_agents.animal_loop import make_agent as make_animal_agent

EPISODE_STEPS = 720
SEED = 42


def timed_wrapper(agent, timings):
    def wrapped(obs):
        start = time.perf_counter()
        action = agent(obs)
        timings.append(time.perf_counter() - start)
        return action
    return wrapped


def run_match(label, opponent_agent, horizon_days="remaining", replan_interval_days=5):
    config = {"episodeSteps": EPISODE_STEPS, "seed": SEED}
    timings = []
    planner = make_planner_agent(config, horizon_days=horizon_days,
                                  replan_interval_days=replan_interval_days, verbose=False)
    wrapped_planner = timed_wrapper(planner, timings)

    env = make("kaggriculture", configuration=config)
    env.run([wrapped_planner, opponent_agent])
    final = env.steps[-1]
    planner_money = final[0].reward
    opp_money = final[1].reward

    result = "WIN" if planner_money > opp_money else ("LOSS" if planner_money < opp_money else "TIE")
    max_t = max(timings) if timings else 0
    avg_t = sum(timings) / len(timings) if timings else 0
    print(f"{label:28s} planner=${planner_money:9.0f}  opp=${opp_money:9.0f}  "
          f"{result:4s}  max_turn={max_t*1000:6.2f}ms  avg_turn={avg_t*1000:5.3f}ms")
    print(f"    replan history: {planner.state['history']}")
    return result, planner_money, opp_money, max_t


def main():
    print("Planner vs Phase 1/2 baselines, full 30-day season, seed=42\n")
    matches = [
        ("vs pass", "pass"),
        ("vs single_WHEAT", make_crop_agent("WHEAT")),
        ("vs single_MELON", make_crop_agent("MELON", wait_days=12)),
        ("vs quadrant_MELON (NW)", make_quadrant_agent("MELON", wait_days=12)),
        ("vs animal_COW", make_animal_agent("COW")),
    ]
    results = []
    for label, opp in matches:
        results.append(run_match(label, opp))

    wins = sum(1 for r in results if r[0] == "WIN")
    print(f"\n{wins}/{len(results)} head-to-head wins.")
    max_turn_overall = max(r[3] for r in results)
    print(f"Slowest single agent(obs) call across all matches: {max_turn_overall*1000:.2f}ms "
          f"(actTimeout budget: 1000ms)")


if __name__ == "__main__":
    main()
