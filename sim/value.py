"""Phase 4: rollout scorer for planner/search.py.

Early versions ranked candidates by *our own ending money* versus an idle
baseline. Public Kaggle losses exposed the flaw in that objective: a policy
can make respectable money and still lose badly if the opponent compounds
faster. The competition is won by final bank *relative to the opponent*, so
planner search should score that margin directly.
"""
import copy

from . import engine as sim_engine
from .obs_adapter import to_obs

PASS_ACTION = {"farmer": ["PASS"], "hands": [], "market": []}


def _idle_policy(obs):
    return PASS_ACTION


def _money_margin(game_state):
    farms = game_state["farms"]
    return farms[0]["money"] - farms[1]["money"]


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
    """Margin delta over `horizon_days` between candidate_policy_fn and an
    optional baseline (default: idle) as player 0.

    Positive means the candidate improves our final lead versus the
    opponent, not merely our absolute bank.
    """
    turns = horizon_days * turns_per_day
    baseline_fn = baseline_policy_fn or _idle_policy

    candidate_final = run_policy(game_state, config, candidate_policy_fn, turns, opponent_policy_fn)
    baseline_final = run_policy(game_state, config, baseline_fn, turns, opponent_policy_fn)

    return _money_margin(candidate_final) - _money_margin(baseline_final)


def rank_policies(game_state, config, named_policies, horizon_days,
                   baseline_policy_fn=None, opponent_policy_fn=None):
    """named_policies: {label: policy_fn}. Returns [(label, rollout_margin), ...]
    sorted best first. Each policy is scored on its own simulated final
    margin versus the opponent.

    opponent_policy_fn (Phase 9): defaults to idle/PASS like everywhere
    else in this module, but planner/search.py passes a policy that mimics
    the opponent's actually-visible strategy (planner/opponent_model.py).
    Since the market in a rollout is genuinely shared between both
    simulated players, running the opponent's mimicked policy alongside
    each candidate makes their likely future selling show up as real price
    pressure in the simulation -- no separate discount formula needed."""
    turns = horizon_days * turns_per_day_default(config)
    results = []
    for label, policy_fn in named_policies.items():
        candidate_final = run_policy(game_state, config, policy_fn, turns, opponent_policy_fn)
        value = _money_margin(candidate_final)
        results.append((label, value))
    return sorted(results, key=lambda kv: -kv[1])


def turns_per_day_default(config):
    return int(config.get("turnsPerDay", 24)) if isinstance(config, dict) else int(getattr(config, "turnsPerDay", 24))
