"""Barathan Aslan replay policy: melon opener into full-map wheat.

This is based on Kaggle episode 91032631:
- day 0: 5 hired hands + 25 melon seeds, no animals
- days 0-9: keep 25 NW melons watered with 6 total workers
- days 10-11: sell melon spike, buy all remaining land
- day 10 onward: hire 11 hands and flood wheat across all quadrants

Unlike v5, this is intended to be a forced opener, not a planner option that
can be ignored in favor of cattle.
"""
from my_agents.multi_worker_crop import LAND_PRICES, QUADRANT_POOLS
from my_agents.single_crop_loop import CROP_INFO


MAX_MARKET_ORDERS = 10
EARLY_HANDS = 5
LATE_HANDS = 11
MELON_STOCK = 25
HARVEST_WAIT = {
    "MELON": 10,
    "WHEAT": 2,
}

NW_ANCHORS = [(4, 4), (3, 4), (1, 4), (4, 1), (1, 1), (2, 2)]
FULL_FARM_ANCHORS = [
    (4, 4), (3, 4), (1, 4), (4, 1), (1, 1), (2, 2),
    (7, 4), (9, 4), (7, 1), (9, 1), (2, 7), (7, 7),
]


def _step_toward(pos, target):
    x, y = pos
    tx, ty = target
    if x != tx:
        return ["EAST"] if tx > x else ["WEST"]
    if y != ty:
        return ["SOUTH"] if ty > y else ["NORTH"]
    return ["PASS"]


def _shed_adjacent(pos, board_size=10):
    half = board_size // 2
    return tuple(pos) in {(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)}


def _crop_wait(crop):
    return HARVEST_WAIT.get(crop, CROP_INFO[crop]["max_yield_day"])


def _partition_tiles(tiles, anchors, unit_count):
    anchors = anchors[:unit_count]
    pools = [[] for _ in anchors]
    for tile in tiles:
        tx, ty = tile
        best = min(
            range(len(anchors)),
            key=lambda idx: (abs(tx - anchors[idx][0]) + abs(ty - anchors[idx][1]), idx),
        )
        pools[best].append(tile)
    return [pool or list(tiles) for pool in pools]


def _active_tiles(me, active_quadrants):
    tiles = []
    for pool in QUADRANT_POOLS[:active_quadrants]:
        for x, y in pool:
            if me["tiles"][y][x] != "LOCKED":
                tiles.append((x, y))
    return tiles


def _worker_pools(me, active_quadrants, unit_count):
    tiles = _active_tiles(me, active_quadrants)
    if active_quadrants <= 1:
        return _partition_tiles(tiles, NW_ANCHORS, unit_count)
    return _partition_tiles(tiles, FULL_FARM_ANCHORS, unit_count)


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
    # Make harvested produce sellable before wandering back into the field.
    if any(inventory.get(item, 0) > 0 for item in ("MELON", "WHEAT", "CARROT")):
        if _shed_adjacent(pos):
            return ["DROP"]
        return _step_toward(pos, (4, 4))

    candidates = []
    fx, fy = pos
    for x, y in tiles:
        need = _tile_need(me["tiles"][y][x], day, planting_crop, seeds)
        if need is None:
            continue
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


def _append_order(market, order):
    if len(market) < MAX_MARKET_ORDERS:
        market.append(order)


def _sell_shed(shed, market, track):
    for product in ("MELON", "WHEAT", "CARROT"):
        qty = shed.get(product, 0)
        if qty > 0:
            _append_order(market, ["SELL", product, qty])
            sold = track["units_sold_by_product"]
            sold[product] = sold.get(product, 0) + qty


def _estimated_sell_value(shed, prices):
    return sum(shed.get(product, 0) * prices.get(product, 1) for product in ("MELON", "WHEAT", "CARROT"))


def _land_orders(me, day, prices, shed, target_quadrants):
    if day < 10:
        return []
    orders = []
    available = me["money"] + _estimated_sell_value(shed, prices)
    unlocked_count = len(me["unlocked_quadrants"])
    while unlocked_count < target_quadrants:
        cost = LAND_PRICES[unlocked_count - 1]
        if available < cost:
            break
        orders.append(["BUY_LAND"])
        available -= cost
        unlocked_count += 1
    return orders


def _planting_crop(day):
    return "WHEAT" if day >= 10 else "MELON"


def _seed_order(me, seeds, day, crop, active_tiles):
    empty_tiles = sum(1 for x, y in active_tiles if me["tiles"][y][x] is None)
    if empty_tiles <= 0:
        return None

    if crop == "MELON":
        if day > 1:
            return None
        planted = sum(
            1
            for x, y in active_tiles
            if isinstance(me["tiles"][y][x], dict)
            and me["tiles"][y][x].get("kind") == "PLANT"
            and me["tiles"][y][x].get("crop") == "MELON"
        )
        desired_stock = max(0, MELON_STOCK - planted)
    else:
        if day > 27:
            return None
        desired_stock = min(80, empty_tiles)

    needed = max(0, min(empty_tiles, desired_stock - seeds.get(crop, 0)))
    seed_cost = CROP_INFO[crop]["seed_cost"]
    if needed <= 0 or me["money"] < seed_cost:
        return None
    qty = int(min(needed, me["money"] // seed_cost))
    return ["BUY_SEED", crop, qty] if qty > 0 else None


def make_agent(track=None, target_quadrants=4):
    if track is None:
        track = {}
    track.setdefault("money_by_day", {})
    track.setdefault("seeds_bought_by_crop", {})
    track.setdefault("units_sold_by_product", {})
    track.setdefault("hire_orders", 0)
    track.setdefault("land_orders", 0)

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

        desired_hands = EARLY_HANDS if day < 10 else LATE_HANDS
        hires_needed = max(0, desired_hands - len(me["hands"]))
        for _ in range(hires_needed):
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
