"""Phase 4: ROI estimator. Given the Phase 3 simulator, turn any candidate
policy (a plain agent(obs) function -- Phase 1/2 agents work unmodified via
sim/obs_adapter.py) into a comparable $/day number: roll the candidate
forward from the current state, roll a baseline (default: idle/PASS)
forward from the same state, and return the money delta. That delta is
directly usable by Phase 5's search to rank candidate intents.
"""
import copy

from . import engine as sim_engine
from .obs_adapter import to_obs

PASS_ACTION = {"farmer": ["PASS"], "hands": [], "market": []}


def _idle_policy(obs):
    return PASS_ACTION


def run_policy(game_state, config, policy_fn, turns, opponent_policy_fn=None):
    """Run policy_fn as player 0 (opponent_policy_fn, default PASS, as player
    1) for `turns` turns from a deep copy of game_state. Does not mutate the
    input; returns the resulting game_state."""
    gs = copy.deepcopy(game_state)
    opponent_fn = opponent_policy_fn or _idle_policy
    for _ in range(turns):
        action0 = policy_fn(to_obs(gs, 0))
        action1 = opponent_fn(to_obs(gs, 1))
        gs = sim_engine.step(gs, [action0, action1], config)
    return gs


def expected_value(game_state, config, candidate_policy_fn, horizon_days,
                    baseline_policy_fn=None, opponent_policy_fn=None, turns_per_day=24):
    """Money delta over `horizon_days` between candidate_policy_fn and
    baseline_policy_fn (default: idle) as player 0, from the same starting
    state. Positive means the candidate is worth taking over doing nothing
    else; this is what Phase 5's search ranks candidate intents by."""
    turns = horizon_days * turns_per_day
    baseline_fn = baseline_policy_fn or _idle_policy

    candidate_final = run_policy(game_state, config, candidate_policy_fn, turns, opponent_policy_fn)
    baseline_final = run_policy(game_state, config, baseline_fn, turns, opponent_policy_fn)

    return candidate_final["farms"][0]["money"] - baseline_final["farms"][0]["money"]


def rank_policies(game_state, config, named_policies, horizon_days,
                   baseline_policy_fn=None, opponent_policy_fn=None):
    """named_policies: {label: policy_fn}. Returns [(label, expected_value), ...]
    sorted best first. Each policy is compared against the SAME baseline
    rollout, computed once and reused (not once per candidate).

    opponent_policy_fn (Phase 9): defaults to idle/PASS like everywhere
    else in this module, but planner/search.py passes a policy that mimics
    the opponent's actually-visible strategy (planner/opponent_model.py).
    Since the market in a rollout is genuinely shared between both
    simulated players, running the opponent's mimicked policy alongside
    each candidate makes their likely future selling show up as real price
    pressure in the simulation -- no separate discount formula needed."""
    turns = horizon_days * turns_per_day_default(config)
    baseline_fn = baseline_policy_fn or _idle_policy
    baseline_final = run_policy(game_state, config, baseline_fn, turns, opponent_policy_fn)
    baseline_money = baseline_final["farms"][0]["money"]

    results = []
    for label, policy_fn in named_policies.items():
        candidate_final = run_policy(game_state, config, policy_fn, turns, opponent_policy_fn)
        value = candidate_final["farms"][0]["money"] - baseline_money
        results.append((label, value))
    return sorted(results, key=lambda kv: -kv[1])


def turns_per_day_default(config):
    return int(config.get("turnsPerDay", 24)) if isinstance(config, dict) else int(getattr(config, "turnsPerDay", 24))
