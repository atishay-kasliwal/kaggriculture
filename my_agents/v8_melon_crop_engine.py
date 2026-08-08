"""Controlled crop-engine experiments after the proven melon opener.

This is a research agent, not the current submission champion. It keeps the
same opening, land timing, and all-11 labor schedule as the champion, while
making the post-day-10 crop engine configurable.
"""
from my_agents.barathan_melon_wheat import (
    EARLY_HANDS,
    LATE_HANDS,
    MELON_STOCK,
    _active_tiles,
    _append_order,
    _land_orders,
    _shed_adjacent,
    _step_toward,
    _worker_pools,
)
from my_agents.single_crop_loop import CROP_INFO


SELL_PRODUCTS = ("MELON", "WHEAT", "CARROT", "TOMATO", "STRAWBERRY")


HARVEST_WAIT = {
    "WHEAT": 2,
    "CARROT": 2,
    "TOMATO": 8,
    "STRAWBERRY": 10,
    "MELON": 10,
}


def _crop_for_day(day, post_day10_crop, late_crop, switch_day):
    if day < 10:
        return "MELON"
    if late_crop is not None and day >= switch_day:
        return late_crop
    return post_day10_crop


def _can_mature(day, crop, final_day=29):
    return day + CROP_INFO[crop]["first_yield_day"] <= final_day


def _crop_wait(crop):
    return HARVEST_WAIT.get(crop, CROP_INFO[crop]["first_yield_day"])


def _sell_all_crops(shed, market, track):
    for product in SELL_PRODUCTS:
        qty = shed.get(product, 0)
        if qty > 0:
            _append_order(market, ["SELL", product, qty])
            sold = track["units_sold_by_product"]
            sold[product] = sold.get(product, 0) + qty


def _tile_need(tile, day, planting_crop, seeds):
    if tile is None:
        return 3 if seeds.get(planting_crop, 0) > 0 else None
    if tile == "LOCKED":
        return None
    if isinstance(tile, dict) and tile.get("kind") == "WEED":
        return 2
    if isinstance(tile, dict) and tile.get("kind") == "PLANT":
        crop = tile.get("crop")
        if not tile.get("watered_today"):
            return 0
        if crop in CROP_INFO:
            age = day - tile["planted_day"]
            if tile.get("yield_units", 0) > 0 and age >= _crop_wait(crop):
                return 1
    return None


def _next_crop_op(me, tiles, pos, day, planting_crop, seeds, inventory):
    if any(inventory.get(item, 0) > 0 for item in ("MELON", "WHEAT", "CARROT", "TOMATO", "STRAWBERRY")):
        if _shed_adjacent(pos):
            return ["DROP"]
        return _step_toward(pos, (4, 4))

    candidates = []
    fx, fy = pos
    for x, y in tiles:
        need = _tile_need(me["tiles"][y][x], day, planting_crop, seeds)
        if need is not None:
            candidates.append((need, abs(x - fx) + abs(y - fy), x, y))
    if not candidates:
        return ["PASS"]
    candidates.sort()
    _need, _dist, tx, ty = candidates[0]
    if (fx, fy) != (tx, ty):
        return _step_toward((fx, fy), (tx, ty))

    tile = me["tiles"][fy][fx]
    if tile is None:
        return ["PLANT", planting_crop]
    if isinstance(tile, dict) and tile.get("kind") == "WEED":
        return ["DIG"]
    if isinstance(tile, dict) and tile.get("kind") == "PLANT":
        if not tile.get("watered_today"):
            return ["WATER"]
        return ["HARVEST"]
    return ["PASS"]


def _seed_order(me, seeds, day, crop, active_tiles, max_seed_stock):
    empty_tiles = sum(1 for x, y in active_tiles if me["tiles"][y][x] is None)
    if empty_tiles <= 0:
        return None

    if crop == "MELON" and day < 10:
        planted = sum(
            1
            for x, y in active_tiles
            if isinstance(me["tiles"][y][x], dict)
            and me["tiles"][y][x].get("kind") == "PLANT"
            and me["tiles"][y][x].get("crop") == "MELON"
        )
        desired_stock = max(0, MELON_STOCK - planted)
    else:
        if not _can_mature(day, crop):
            return None
        desired_stock = min(max_seed_stock, empty_tiles)

    needed = max(0, min(empty_tiles, desired_stock - seeds.get(crop, 0)))
    seed_cost = CROP_INFO[crop]["seed_cost"]
    if needed <= 0 or me["money"] < seed_cost:
        return None
    qty = int(min(needed, me["money"] // seed_cost))
    return ["BUY_SEED", crop, qty] if qty > 0 else None


def make_agent(
    track=None,
    target_quadrants=4,
    post_day10_crop="WHEAT",
    late_crop=None,
    switch_day=20,
    max_seed_stock=80,
):
    if track is None:
        track = {}
    track.setdefault("money_by_day", {})
    track.setdefault("seeds_bought_by_crop", {})
    track.setdefault("units_sold_by_product", {})
    track.setdefault("hire_orders", 0)
    track.setdefault("land_orders", 0)
    track.setdefault("crop_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]
        prices = obs["market"]["prices"]
        track["money_by_day"][day] = me["money"]

        planting_crop = _crop_for_day(day, post_day10_crop, late_crop, switch_day)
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
