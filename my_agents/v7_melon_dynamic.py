"""V7 hypothesis: Barathan melon opener with tunable late labor.

V6 proved that the replay-copied melon -> land -> wheat line is much safer
than letting the planner drift into cattle. V7 keeps that opener and exposes
the biggest unproven assumption as a parameter: how many hands to hire after
the day-10 cash spike, especially in the endgame.
"""
from my_agents.barathan_melon_wheat import (
    EARLY_HANDS,
    _active_tiles,
    _append_order,
    _land_orders,
    _next_crop_op,
    _planting_crop,
    _seed_order,
    _sell_shed,
    _worker_pools,
)


def _scheduled_hands(day, late_hands, day24_hands, day28_hands, day29_hands):
    if day < 10:
        return EARLY_HANDS
    if day < 24:
        return late_hands
    if day < 28:
        return day24_hands
    if day == 28:
        return day28_hands
    return day29_hands


def make_agent(
    track=None,
    target_quadrants=4,
    late_hands=11,
    day24_hands=10,
    day28_hands=8,
    day29_hands=6,
):
    if track is None:
        track = {}
    track.setdefault("money_by_day", {})
    track.setdefault("seeds_bought_by_crop", {})
    track.setdefault("units_sold_by_product", {})
    track.setdefault("hire_orders", 0)
    track.setdefault("land_orders", 0)
    track.setdefault("desired_hands_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]
        prices = obs["market"]["prices"]
        track["money_by_day"][day] = me["money"]

        planting_crop = _planting_crop(day)
        market = []

        _sell_shed(private["shed"], market, track)
        land_orders = _land_orders(me, day, prices, private["shed"], target_quadrants)
        for order in land_orders:
            _append_order(market, order)
        track["land_orders"] += len(land_orders)

        active_quadrants = min(target_quadrants, len(me["unlocked_quadrants"]) + len(land_orders))
        active_tiles = _active_tiles(me, active_quadrants)
        seed_order = _seed_order(me, private["seeds"], day, planting_crop, active_tiles)
        if seed_order is not None:
            _append_order(market, seed_order)
            bought = track["seeds_bought_by_crop"]
            bought[planting_crop] = bought.get(planting_crop, 0) + seed_order[2]

        desired_hands = _scheduled_hands(
            day,
            late_hands=late_hands,
            day24_hands=day24_hands,
            day28_hands=day28_hands,
            day29_hands=day29_hands,
        )
        track["desired_hands_by_day"][day] = desired_hands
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
