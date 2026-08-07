"""Wraps planner/search.py's periodic strategy choice into a live agent(obs)
function: replans every `replan_interval_days` (search runs off the REAL
game state each time, not a stale snapshot), delegating actual turns to
whichever candidate policy search picked, then layers two policy-agnostic
safety nets on top of the chosen action (Phase 6's endgame purchase guard,
Phase 7's emergency_handler for orphaned at-risk tiles from a strategy
switch)."""
from sim.mechanics import CROPS, ANIMALS
from . import search as search_module
from .emergency_handler import apply_emergency_override


def _suppress_wasted_purchases(action, days_remaining):
    """Strip BUY_SEED/BUY_ANIMAL orders that can't possibly reach a first
    harvest before the season ends. Seeds have no SELL path once bought
    (see sim/mechanics.py -- private["seeds"] never feeds a SELL order), so
    a seed bought too late is pure sunk cost; an animal bought too late is
    the buy cost plus whatever feed it ate for nothing. This is what closes
    the gap tools/measure_liquidation.py found (~11% of final money stranded
    in unplantable seeds bought right up to the end)."""
    market = action.get("market", []) if isinstance(action, dict) else []
    if not market:
        return action

    filtered = []
    for order in market:
        if not (isinstance(order, list) and order):
            continue
        op = order[0]
        if op == "BUY_SEED" and len(order) >= 2 and order[1] in CROPS:
            first_yield = CROPS[order[1]]["first_yield_day"]
            if days_remaining < first_yield + 1:
                continue  # can't grow it, let alone sell it, in time
        elif op == "BUY_ANIMAL" and len(order) >= 2 and order[1] in ANIMALS:
            first_yield = ANIMALS[order[1]]["first_yield_day"]
            if days_remaining < first_yield + 1:
                continue
        filtered.append(order)

    if filtered == market:
        return action
    new_action = dict(action)
    new_action["market"] = filtered
    return new_action


def make_planner_agent(config, horizon_days="remaining", replan_interval_days=5,
                        season_days=None, candidates=None, verbose=False):
    """horizon_days: an int, or "remaining" (default) to evaluate each
    candidate over the rest of the season. A short fixed horizon is
    dangerously myopic here -- e.g. a 7-day window can't see COW/SHEEP's
    payoff at all (their first yield lands on day 8), so it locks onto a
    fast-starting but much worse long-run choice (GOOSE) and never
    reconsiders. See tools/run_planner_headtohead.py's horizon sweep.

    season_days: defaults to config["episodeSteps"] / config["turnsPerDay"]
    (derived from the actual game config, not assumed to be 30) so this
    still works correctly under a non-default episodeSteps.

    replan_interval_days: NOT ROI-derived -- there's no clean "ROI of
    replanning" the way there's an ROI of buying land. It trades search
    freshness against compute; at ~2-4ms average per full candidate search
    (tools/run_planner_headtohead.py), a much shorter interval would still
    fit comfortably in the 1s actTimeout, so 5 is a conservative, safe
    default rather than a load-bearing threshold. The two safety nets below
    (endgame purchase guard, emergency_handler) run every turn regardless
    of replan cadence, which is what actually keeps the gap between
    replans from mattering much."""
    if season_days is None:
        turns_per_day = config.get("turnsPerDay", 24) if isinstance(config, dict) else getattr(config, "turnsPerDay", 24)
        episode_steps = config.get("episodeSteps", 720) if isinstance(config, dict) else getattr(config, "episodeSteps", 720)
        season_days = episode_steps // turns_per_day
    state = {"active_label": None, "active_agent": None, "last_replan_day": -1, "history": []}

    def agent(obs):
        day = obs["day"]
        should_replan = (
            state["active_agent"] is None
            or day - state["last_replan_day"] >= replan_interval_days
        )
        if should_replan:
            effective_horizon = (
                max(1, season_days - day) if horizon_days == "remaining" else horizon_days
            )
            label, active_agent, ranked = search_module.choose_strategy(obs, config, effective_horizon, candidates)
            state["active_label"] = label
            state["active_agent"] = active_agent
            state["last_replan_day"] = day
            state["history"].append((day, label, ranked[:3]))
            if verbose:
                print(f"[planner] day {day}: replanned -> {label}  top3={ranked[:3]}")
        action = state["active_agent"](obs)
        action = _suppress_wasted_purchases(action, season_days - day)
        me = obs["farms"][obs["player"]]
        return apply_emergency_override(action, me)

    agent.state = state
    return agent
