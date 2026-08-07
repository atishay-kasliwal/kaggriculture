"""Phase 9 validation, isolated from head-to-head noise: let a real "big
single crop" opponent (quadrant_crop MELON) establish a large operation for
several real days, then compare planner/search.py's candidate ranking with
opponent modeling on vs off from the SAME real game state. If it's working:
melon-competing candidates should score lower (relative to non-competing
ones) with modeling on, and the simulator's projected end-of-horizon MELON
price should track the opponent's actual harvest timing (lower when their
mimicked policy is still selling than when they're assumed idle).
"""
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from sim.engine import step as sim_step
from sim.obs_adapter import from_obs, to_obs
from planner.search import choose_strategy
from planner.opponent_model import mimic_opponent_policy, infer_opponent_focus
from my_agents.quadrant_crop import make_agent as make_quadrant_agent

CONFIG = {"episodeSteps": 720, "seed": 42}
ESTABLISH_DAYS = 15
PASS_ACTION = {"farmer": ["PASS"], "hands": [], "market": []}


def establish_opponent_and_capture_obs():
    """Run the real env with player 1 = an aggressive melon flooder for
    ESTABLISH_DAYS, player 0 idle; return player 0's observation at that
    point (a real, lived-in game state with a real opponent farm)."""
    opponent = make_quadrant_agent("MELON", wait_days=12)
    captured = {}

    def probe(obs):
        if obs["day"] == ESTABLISH_DAYS and "obs" not in captured:
            captured["obs"] = obs
        return PASS_ACTION

    env = make("kaggriculture", configuration=CONFIG)
    env.run([probe, opponent])
    return captured["obs"]


def compare_rankings(obs):
    print(f"Opponent's inferred focus after {ESTABLISH_DAYS} days: "
          f"{infer_opponent_focus(obs['farms'][1])}\n")

    remaining = 30 - obs["day"]
    _, _, ranked_modeled = choose_strategy(obs, CONFIG, remaining, model_opponent=True)
    _, _, ranked_idle = choose_strategy(obs, CONFIG, remaining, model_opponent=False)

    idle_by_label = dict(ranked_idle)
    print(f"{'candidate':22s} {'idle-opponent':>14s} {'modeled-opponent':>18s} {'delta':>10s}")
    for label, modeled_value in ranked_modeled:
        idle_value = idle_by_label.get(label, float("nan"))
        delta = modeled_value - idle_value
        flag = "  <- melon-competing" if "MELON" in label else ""
        print(f"{label:22s} {idle_value:14.0f} {modeled_value:18.0f} {delta:10.0f}{flag}")

    melon_candidates = [l for l, _ in ranked_idle if "MELON" in l]
    non_melon_candidates = [l for l, _ in ranked_idle if "MELON" not in l]
    avg_melon_delta = sum(dict(ranked_modeled)[l] - idle_by_label[l] for l in melon_candidates) / len(melon_candidates)
    avg_other_delta = sum(dict(ranked_modeled)[l] - idle_by_label[l] for l in non_melon_candidates) / len(non_melon_candidates)
    print(f"\nAvg delta for melon-competing candidates: {avg_melon_delta:.0f}")
    print(f"Avg delta for non-competing candidates:    {avg_other_delta:.0f}")
    print("-> melon-competing candidates should drop more (more negative delta) "
          "than non-competing ones if the model is correctly pricing in the "
          "opponent's continued selling.")


def compare_projected_price(obs):
    """Roll a short simulated rollout forward with the opponent mimicked vs
    assumed idle, holding player 0 idle in both, and compare the projected
    MELON price at the end -- this is the literal 'projected price ranking
    tracks the opponent's actual harvest timing' success criterion."""
    game_state = from_obs(obs)
    mimicked = mimic_opponent_policy(game_state["farms"][1])

    def rollout(opponent_fn, days=20):
        # Long enough for the mimicked policy to complete at least one full
        # melon cycle (max_yield_day=12) starting from scratch -- since the
        # opponent's real private seed/shed state is genuinely unknown
        # (sim/obs_adapter.from_obs resets it), the mimicked policy has to
        # re-establish its cycle from nothing, not continue an in-progress
        # one. A too-short window (originally 10 days) shows no difference
        # at all even though the model is working correctly, for the same
        # reason a too-short SEARCH horizon was myopic in Phase 5.
        import copy
        gs = copy.deepcopy(game_state)
        for _ in range(days * 24):
            a0 = PASS_ACTION
            a1 = opponent_fn(to_obs(gs, 1))
            gs = sim_step(gs, [a0, a1], CONFIG)
        return gs["market"]["prices"]["MELON"]

    idle_price = rollout(lambda obs: PASS_ACTION)
    modeled_price = rollout(mimicked)
    print(f"\nProjected MELON price 10 sim-days out:")
    print(f"  assuming opponent goes idle:        ${idle_price}")
    print(f"  assuming opponent keeps flooding:    ${modeled_price}")
    print(f"  -> {'model correctly anticipates a lower price' if modeled_price < idle_price else 'NO DIFFERENCE -- model not working as expected'}")


def main():
    obs = establish_opponent_and_capture_obs()
    compare_rankings(obs)
    compare_projected_price(obs)


if __name__ == "__main__":
    main()
