"""Beam search over candidate strategies: score every candidate via
sim/value.py's expected_value (a simulated rollout from the current real
game state, seeded through sim/obs_adapter.py's from_obs), keep the best.

Deliberately simple for Phase 5 -- "beam width" here is the whole candidate
set (small enough to score exhaustively rather than prune), and depth is
just horizon_days (a single multi-day rollout per candidate, not a tree of
sequential decisions). MCTS / tree search over composable intents is
Phase 10 polish once this simpler version is proven out.
"""
from sim.value import rank_policies
from sim.obs_adapter import from_obs
from . import candidates as candidate_module


def choose_strategy(obs, config, horizon_days, candidates=None):
    """Returns (best_label, best_agent, ranked=[(label, value), ...] best-first).
    Uses rank_policies (one shared idle-baseline rollout) rather than calling
    expected_value per candidate -- that would recompute the same baseline
    rollout once per candidate for no reason, roughly doubling wall time at
    exactly the horizon length (a full season, worst case) where it matters
    most for staying under the 1s actTimeout.

    horizon_days has no default on purpose (Phase 8): a fixed short horizon
    like 7 is dangerously myopic in this game -- it's exactly the value that
    caused this same search to lock onto GOOSE over COW/SHEEP for an entire
    season in Phase 5, because a 7-day window can't see a first yield that
    lands on day 8. planner/executor.py always computes an explicit
    "remaining season length" horizon; any other caller has to make a
    conscious choice instead of silently inheriting that already-proven-wrong
    default."""
    game_state = from_obs(obs)
    cands = candidates or candidate_module.default_candidates()

    named_policies = {label: factory() for label, factory in cands.items()}
    results = rank_policies(game_state, config, named_policies, horizon_days)

    best_label = results[0][0]
    # Fresh instance for actual play -- the one used for scoring already
    # carries a rollout's worth of mutated `track` state.
    best_agent = cands[best_label]()
    return best_label, best_agent, results
