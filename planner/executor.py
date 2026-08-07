"""Wrap planner/search.py into a live agent(obs).

The original day-granularity cadence was too slow for public Kaggle games:
loss reviews showed the opponent's opening often became obvious within the
first few turns, while the planner waited whole days before reconsidering.
This version still replans periodically, but it also revisits the choice
quickly during the opening and immediately when the visible opponent focus
changes.
"""
from sim.mechanics import CROPS, ANIMALS
from . import search as search_module
from .emergency_handler import apply_emergency_override
from .opponent_model import infer_opponent_focus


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
                        season_days=None, candidates=None, verbose=False,
                        early_replan_turns=6, early_replan_days=3):
    """horizon_days: an int, or "remaining" (default) to evaluate each
    candidate over the rest of the season. A short fixed horizon is
    dangerously myopic here -- e.g. a 7-day window can't see COW/SHEEP's
    payoff at all (their first yield lands on day 8), so it locks onto a
    fast-starting but much worse long-run choice (GOOSE) and never
    reconsiders. See tools/run_planner_headtohead.py's horizon sweep.

    season_days: defaults to config["episodeSteps"] / config["turnsPerDay"]
    (derived from the actual game config, not assumed to be 30) so this
    still works correctly under a non-default episodeSteps.

    replan_interval_days: slow background cadence once the opening has
    settled.

    early_replan_turns / early_replan_days: during the first few days, allow
    faster intra-day replans so a candidate chosen from an information-poor
    turn-0 state can be replaced once the opponent's real opener is visible.
    """
    if season_days is None:
        turns_per_day = config.get("turnsPerDay", 24) if isinstance(config, dict) else getattr(config, "turnsPerDay", 24)
        episode_steps = config.get("episodeSteps", 720) if isinstance(config, dict) else getattr(config, "episodeSteps", 720)
        season_days = episode_steps // turns_per_day
    else:
        turns_per_day = config.get("turnsPerDay", 24) if isinstance(config, dict) else getattr(config, "turnsPerDay", 24)
    state = {
        "active_label": None,
        "active_agent": None,
        "last_replan_day": -1,
        "last_replan_step": -10**9,
        "last_opponent_focus": None,
        "history": [],
    }

    def agent(obs):
        day = obs["day"]
        step = obs.get("step", day * turns_per_day + obs.get("hour", 0))
        opponent_focus = infer_opponent_focus(obs["farms"][1 - obs["player"]])
        focus_changed = opponent_focus is not None and opponent_focus != state["last_opponent_focus"]
        opening_refresh_due = (
            early_replan_turns is not None
            and early_replan_turns > 0
            and day < early_replan_days
            and step - state["last_replan_step"] >= early_replan_turns
        )
        should_replan = (
            state["active_agent"] is None
            or focus_changed
            or opening_refresh_due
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
            state["last_replan_step"] = step
            state["last_opponent_focus"] = opponent_focus
            state["history"].append((day, label, ranked[:3]))
            if verbose:
                print(f"[planner] day {day}: replanned -> {label}  top3={ranked[:3]}")
        action = state["active_agent"](obs)
        action = _suppress_wasted_purchases(action, season_days - day)
        me = obs["farms"][obs["player"]]
        return apply_emergency_override(action, me)

    agent.state = state
    return agent
