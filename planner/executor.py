"""Wraps planner/search.py's periodic strategy choice into a live agent(obs)
function: replans every `replan_interval_days` (search runs off the REAL
game state each time, not a stale snapshot), delegating actual turns to
whichever candidate policy search picked.

Known limitation: switching strategies mid-game doesn't clean up whatever
the previous strategy left behind (e.g. a still-growing crop of a different
type sitting on the "home" tile) -- the new policy just ignores tiles it
doesn't recognize as its own crop/animal until they naturally decay or get
DIG'd. Not fixed here; Phase 7's emergency_handler / a smarter transition
step is the right place for it if replanning turns out to switch often in
practice (see tools/run_planner_headtohead.py for how often it actually does).
"""
from sim.mechanics import CROPS, ANIMALS
from . import search as search_module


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
                        season_days=30, candidates=None, verbose=False):
    """horizon_days: an int, or "remaining" (default) to evaluate each
    candidate over the rest of the season. A short fixed horizon is
    dangerously myopic here -- e.g. a 7-day window can't see COW/SHEEP's
    payoff at all (their first yield lands on day 8), so it locks onto a
    fast-starting but much worse long-run choice (GOOSE) and never
    reconsiders. See tools/run_planner_headtohead.py's horizon sweep."""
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
        return _suppress_wasted_purchases(action, season_days - day)

    agent.state = state
    return agent
