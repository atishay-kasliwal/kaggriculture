"""Phase 2: validate the live engine's market behavior against the documented
formula (my_agents/market_formula.py), plus a town-only price-drift baseline
and a two-player concurrent-selling check.

Scope note: only WHEAT and FERTILIZER can be bought via BUY_PRODUCT, so those
are the only resources where we can put an exact, arbitrary quantity on the
scarcity (buy) side from a fresh env. Every other resource can only be
acquired by actually growing/harvesting it, so their sell-side (glut) checks
use realistic, farmable quantities rather than the table's T-scale
checkpoints -- validating the curve's *shape* near I0, not the extreme end.
"""
import csv
import sys

sys.path.insert(0, ".")
from kaggle_environments import make
from my_agents.market_formula import predict_price, MARKET_PARAMS
from my_agents.single_crop_loop import CROP_INFO, TILE as CROP_TILE

EPISODE_STEPS_SHORT = 48


def _make_buy_once_agent(resource, n):
    # kaggle_environments calls agent(observation, configuration) and
    # truncates by co_argcount -- a `def agent(obs, n=n)` second positional
    # parameter silently receives `configuration`, not the intended default.
    # A real nested closure (single `obs` param) avoids that entirely.
    def agent(obs):
        if obs["step"] == 0:
            return {"farmer": ["PASS"], "hands": [], "market": [["BUY_PRODUCT", resource, n]]}
        return {"farmer": ["PASS"], "hands": [], "market": []}
    return agent


def buy_side_probe(resource, quantities):
    """Fresh env per quantity: one BUY_PRODUCT order, compare next-turn quoted
    price against predict_price(resource, inv_after). Money-limited: a large
    n may not fully execute if the price climb exhausts the $3000 budget
    mid-order (README: "if a player runs out of money mid-order, the order
    is stopped") -- inv_after/n_actually_bought makes that visible rather
    than silently wrong."""
    rows = []
    for n in quantities:
        agent = _make_buy_once_agent(resource, n)
        env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS_SHORT})
        env.run([agent, "pass"])
        obs_after = env.steps[2][0].observation
        measured = obs_after["market"]["prices"][resource]
        inv_after = obs_after["market"]["inventory"][resource]
        n_actually_bought = obs_after["private"]["shed"].get(resource, 0)
        predicted = predict_price(resource, inv_after)
        rows.append({
            "resource": resource, "side": "buy", "n": n,
            "n_actually_bought": n_actually_bought,
            "inv_after": inv_after, "measured_price": measured,
            "predicted_price": predicted, "match": measured == predicted,
        })
    return rows


def round_trip_check(resource, n):
    """Buy n then sell whatever actually landed in the shed (a large n may be
    money-capped, see buy_side_probe); README claims a same-turn-adjacent
    buy+sell nets ~$0 against an otherwise-unchanged market."""
    sold = {}

    def agent(obs):
        if obs["step"] == 0:
            return {"farmer": ["PASS"], "hands": [], "market": [["BUY_PRODUCT", resource, n]]}
        if obs["step"] == 1 and "n" not in sold:
            shed_qty = obs["private"]["shed"].get(resource, 0)
            sold["n"] = shed_qty
            return {"farmer": ["PASS"], "hands": [], "market": [["SELL", resource, shed_qty]]}
        return {"farmer": ["PASS"], "hands": [], "market": []}

    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS_SHORT})
    env.run([agent, "pass"])
    final_money = env.steps[-1][0].reward
    net = final_money - 3000
    print(f"Round-trip check ({resource}): bought+sold {sold.get('n')} units "
          f"(requested {n}), net money change = {net} (README claims ~0)")


def sell_side_probe_via_farming(crop, days_to_farm):
    """Grow a realistic stockpile (plant/water/harvest/replant, but never
    sell -- unlike single_crop_loop, which sells every turn and would leave
    nothing to dump), then unload it all in one SELL order and compare price
    before/after against the formula."""
    info = CROP_INFO[crop]
    seed_cost, first_yield_day = info["seed_cost"], info["first_yield_day"]
    harvest_wait = info["max_yield_day"]
    x, y = CROP_TILE
    steps_to_farm = days_to_farm * 24

    stockpile = {}

    def farm_no_sell(obs):
        me = obs["farms"][obs["player"]]
        private = obs["private"]
        day = obs["day"]
        tile = me["tiles"][y][x]
        seeds = private["seeds"].get(crop, 0)

        market = []
        if seeds == 0 and tile is None and me["money"] >= seed_cost:
            market.append(["BUY_SEED", crop, 1])

        farmer_op = ["PASS"]
        if tile is None and seeds > 0:
            farmer_op = ["PLANT", crop]
        elif isinstance(tile, dict) and tile.get("kind") == "PLANT":
            age = day - tile["planted_day"]
            if not tile["watered_today"]:
                farmer_op = ["WATER"]
            elif tile["yield_units"] > 0 and age >= max(first_yield_day, harvest_wait):
                farmer_op = ["HARVEST"]
        return {"farmer": farmer_op, "hands": [], "market": market}

    def farm_then_dump(obs):
        if obs["step"] < steps_to_farm:
            return farm_no_sell(obs)
        shed_qty = obs["private"]["shed"].get(crop, 0)
        if shed_qty > 0 and "n" not in stockpile:
            stockpile["n"] = shed_qty
            stockpile["price_before"] = obs["market"]["prices"][crop]
            stockpile["inv_before"] = obs["market"]["inventory"][crop]
            return {"farmer": ["PASS"], "hands": [], "market": [["SELL", crop, shed_qty]]}
        return {"farmer": ["PASS"], "hands": [], "market": []}

    env = make("kaggriculture", configuration={"episodeSteps": steps_to_farm + 24})
    env.run([farm_then_dump, "pass"])

    if "n" not in stockpile:
        return None

    final_obs = env.steps[-1][0].observation
    inv_after = final_obs["market"]["inventory"][crop]
    measured_after = final_obs["market"]["prices"][crop]
    predicted_after = predict_price(crop, inv_after)
    return {
        "resource": crop, "side": "sell", "n": stockpile["n"],
        "inv_after": inv_after, "measured_price": measured_after,
        "predicted_price": predicted_after, "match": measured_after == predicted_after,
    }


def two_player_concurrent_sell(resource="WHEAT", n=100):
    """Two copies of the same aggressive agent buying then selling the same
    resource simultaneously -- confirms the 'one unit at a time, alternating
    across players' processing claim. Each sells whatever it actually bought
    (see buy_side_probe's money-cap note), so the final inventory is
    predictable even if n itself gets capped."""
    def agent(obs):
        if obs["step"] == 0:
            return {"farmer": ["PASS"], "hands": [], "market": [["BUY_PRODUCT", resource, n]]}
        if obs["step"] == 1:
            shed_qty = obs["private"]["shed"].get(resource, 0)
            if shed_qty > 0:
                return {"farmer": ["PASS"], "hands": [], "market": [["SELL", resource, shed_qty]]}
        return {"farmer": ["PASS"], "hands": [], "market": []}

    env = make("kaggriculture", configuration={"episodeSteps": EPISODE_STEPS_SHORT})
    env.run([agent, agent])
    final_obs = env.steps[-1][0].observation
    inv_after = final_obs["market"]["inventory"][resource]
    measured = final_obs["market"]["prices"][resource]
    predicted = predict_price(resource, inv_after)
    print(f"Two-player concurrent sell ({resource}, both request {n}): "
          f"inv_after={inv_after} measured={measured} predicted={predicted} "
          f"match={measured == predicted}")


def town_drift_baseline():
    """PASS vs PASS for the full season; log market prices per day."""
    resources = list(MARKET_PARAMS.keys())
    daily_prices = {}

    def probe(obs):
        daily_prices[obs["day"]] = dict(obs["market"]["prices"])
        return {"farmer": ["PASS"], "hands": [], "market": []}

    env = make("kaggriculture", configuration={"episodeSteps": 720})
    env.run([probe, "pass"])

    with open("analysis/town_drift_baseline.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["day"] + resources)
        writer.writeheader()
        for day in sorted(daily_prices):
            row = {"day": day}
            row.update(daily_prices[day])
            writer.writerow(row)
    print(f"town_drift_baseline.csv written ({len(daily_prices)} days)")


def main():
    rows = []
    rows += buy_side_probe("WHEAT", [10, 50, 100, 200, 400])
    rows += buy_side_probe("FERTILIZER", [10, 50, 100, 200])

    for crop, days in [("MELON", 30), ("WHEAT", 30)]:
        r = sell_side_probe_via_farming(crop, days_to_farm=days)
        if r:
            rows.append(r)

    with open("analysis/market_impact_curves.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print("resource | side | n_req | n_actual | inv_after | measured | predicted | match")
    for r in rows:
        n_actual = r.get("n_actually_bought", r["n"])
        print(f"{r['resource']:11s} {r['side']:4s} {r['n']:5d} {n_actual:5d} {r['inv_after']:6d} "
              f"{r['measured_price']:5d} {r['predicted_price']:5d} {r['match']}")

    print()
    round_trip_check("WHEAT", 100)

    print()
    two_player_concurrent_sell("WHEAT", 100)

    print()
    town_drift_baseline()


if __name__ == "__main__":
    main()
