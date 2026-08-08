"""V9 adaptive crop engine.

This challenger keeps the proven melon opener, full-land timing, and all-11
labor schedule. The only new idea is opponent-aware crop selection after the
day-10 melon payout:

- Use WHEAT when the opponent already looks like the replay-backed Barathan
  pressure line.
- Use STRAWBERRY otherwise, because the passive/built-in sweep showed a much
  higher ceiling when the opponent is not applying that pressure.
"""
from my_agents.barathan_melon_wheat import (
    EARLY_HANDS,
    LATE_HANDS,
    _active_tiles,
    _append_order,
    _land_orders,
    _worker_pools,
)
from my_agents.v8_melon_crop_engine import (
    _next_crop_op,
    _seed_order,
    _sell_all_crops,
)


def _plant_count(farm, crop):
    return sum(
        isinstance(tile, dict)
        and tile.get("kind") == "PLANT"
        and tile.get("crop") == crop
        for row in farm["tiles"]
        for tile in row
    )


def _pressure_snapshot(opponent):
    return {
        "hands": len(opponent["hands"]),
        "land": len(opponent["unlocked_quadrants"]),
        "melon_plants": _plant_count(opponent, "MELON"),
        "wheat_plants": _plant_count(opponent, "WHEAT"),
    }


def _record_pressure(track, opponent, day):
    snapshot = _pressure_snapshot(opponent)
    track["opponent_pressure_by_day"][day] = snapshot
    peaks = track["opponent_pressure_peaks"]
    for key, value in snapshot.items():
        peaks[key] = max(peaks.get(key, 0), value)
    return snapshot


def _looks_like_barathan_pressure(track, snapshot, day):
    peaks = track["opponent_pressure_peaks"]
    early_melon_wall = peaks.get("melon_plants", 0) >= 20 and peaks.get("hands", 0) >= 4
    late_land_labor = snapshot["land"] >= 3 and snapshot["hands"] >= 8
    wheat_flood_seen = day >= 11 and snapshot["wheat_plants"] >= 20
    return early_melon_wall or late_land_labor or wheat_flood_seen


def _choose_engine(track, snapshot, day):
    if day < 10:
        return "MELON"
    if track.get("chosen_post_melon_engine") is None:
        if _looks_like_barathan_pressure(track, snapshot, day):
            engine = "WHEAT"
            reason = "opponent_pressure"
        else:
            engine = "STRAWBERRY"
            reason = "no_pressure_detected"
        track["chosen_post_melon_engine"] = engine
        track["chosen_post_melon_reason"] = reason
    return track["chosen_post_melon_engine"]


def make_agent(track=None, target_quadrants=4, max_seed_stock=80):
    if track is None:
        track = {}
    track.setdefault("money_by_day", {})
    track.setdefault("seeds_bought_by_crop", {})
    track.setdefault("units_sold_by_product", {})
    track.setdefault("hire_orders", 0)
    track.setdefault("land_orders", 0)
    track.setdefault("crop_by_day", {})
    track.setdefault("opponent_pressure_by_day", {})
    track.setdefault("opponent_pressure_peaks", {})
    track.setdefault("chosen_post_melon_engine", None)
    track.setdefault("chosen_post_melon_reason", None)

    def agent(obs):
        player = obs["player"]
        opponent_index = 1 - player
        me = obs["farms"][player]
        opponent = obs["farms"][opponent_index]
        private = obs["private"]
        day = obs["day"]
        prices = obs["market"]["prices"]
        track["money_by_day"][day] = me["money"]
        pressure_snapshot = _record_pressure(track, opponent, day)

        planting_crop = _choose_engine(track, pressure_snapshot, day)
        track["crop_by_day"][day] = planting_crop
        market = []

        _sell_all_crops(private["shed"], market, track)
        land_orders = _land_orders(me, day, prices, private["shed"], target_quadrants)
        for order in land_orders:
            _append_order(market, order)
        track["land_orders"] += len(land_orders)

        active_quadrants = min(target_quadrants, len(me["unlocked_quadrants"]) + len(land_orders))
        active_tiles = _active_tiles(me, active_quadrants)
        seed_order = _seed_order(me, private["seeds"], day, planting_crop, active_tiles, max_seed_stock)
        if seed_order is not None:
            _append_order(market, seed_order)
            bought = track["seeds_bought_by_crop"]
            bought[planting_crop] = bought.get(planting_crop, 0) + seed_order[2]

        desired_hands = EARLY_HANDS if day < 10 else LATE_HANDS
        for _ in range(max(0, desired_hands - len(me["hands"]))):
            before = len(market)
            _append_order(market, ["HIRE"])
            track["hire_orders"] += int(len(market) > before)

        unit_count = 1 + len(me["hands"])
        pools = _worker_pools(me, active_quadrants, max(1, unit_count))
        inventories = private["inventories"]
        farmer_inv = inventories[0] if inventories else {}
        farmer_op = _next_crop_op(
            me, pools[0], me["farmer"], day, planting_crop, private["seeds"], farmer_inv
        )

        hands_ops = []
        for index, pos in enumerate(me["hands"]):
            inv = inventories[index + 1] if len(inventories) > index + 1 else {}
            pool = pools[min(index + 1, len(pools) - 1)]
            hands_ops.append(_next_crop_op(me, pool, pos, day, planting_crop, private["seeds"], inv))

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
