"""Hybrid fixed policy: scale crops first, then layer in animals.

The key design constraint is to avoid the fake "transition" where we simply
stop managing crops the moment we buy animals. This policy reserves the
future animal tiles from day 0, keeps crop workers active across the chosen
quadrants, and then repurposes the farmer plus optional extra hands into a
small herd after the transition trigger.
"""
from my_agents.animal_loop import ANIMAL_INFO, WHEAT_STOCK_BATCH
from my_agents.multi_worker_crop import LAND_PRICES, QUADRANT_POOLS
from my_agents.path_planner import data_driven_seed_cap, next_op_for_crop
from my_agents.single_crop_loop import CROP_INFO


FARMER_ANIMAL_TILE = (4, 4)
HAND_ANIMAL_TILES = [(3, 4), (2, 4), (1, 4)]
SHED_WAYPOINT = (4, 4)


def _shed_adjacent(pos, board_size=10):
    half = board_size // 2
    return tuple(pos) in {(half - 1, half - 1), (half, half - 1), (half - 1, half), (half, half)}


def _step_toward(pos, target):
    x, y = pos
    tx, ty = target
    if x != tx:
        return ["EAST"] if tx > x else ["WEST"]
    if y != ty:
        return ["SOUTH"] if ty > y else ["NORTH"]
    return ["PASS"]


def _track_spend(track, key, amount):
    track[key] += amount
    track["spent_total"] += amount


def _record_sale(track, item, qty):
    if qty <= 0:
        return
    track["units_sold"] += qty
    sold = track["units_sold_by_product"]
    sold[item] = sold.get(item, 0) + qty


def _sell_from_shed(shed, crop, animals, market, track):
    crop_qty = shed.get(crop, 0)
    if crop_qty > 0:
        market.append(["SELL", crop, crop_qty])
        _record_sale(track, crop, crop_qty)

    products = {ANIMAL_INFO[animal]["product"] for animal in animals}
    for product in sorted(products):
        qty = shed.get(product, 0)
        if qty > 0:
            market.append(["SELL", product, qty])
            _record_sale(track, product, qty)

    fert_qty = shed.get("FERTILIZER", 0)
    if fert_qty > 0:
        market.append(["SELL", "FERTILIZER", fert_qty])
        _record_sale(track, "FERTILIZER", fert_qty)


def _farmer_animal_op(me, inv, shed, pos, animal, market, track, market_prices):
    if tuple(pos) != FARMER_ANIMAL_TILE:
        return _step_toward(pos, FARMER_ANIMAL_TILE)

    info = ANIMAL_INFO[animal]
    structure = info["structure"]
    build_op = "BUILD_COOP" if structure == "COOP" else "BUILD_PASTURE"
    x, y = FARMER_ANIMAL_TILE
    tile = me["tiles"][y][x]

    if tile is None:
        return [build_op]
    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") is None:
        if inv.get(animal, 0) > 0:
            return ["PLACE", animal]
        if shed.get(animal, 0) > 0:
            return ["PICKUP", animal, 1]
        if me["money"] >= info["buy_cost"]:
            market.append(["BUY_ANIMAL", animal, 1])
            _track_spend(track, "spent_animal", info["buy_cost"])
        return ["PASS"]
    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") == animal:
        if not tile["fed_today"]:
            if inv.get("WHEAT", 0) > 0:
                return ["FEED"]
            if shed.get("WHEAT", 0) > 0:
                return ["PICKUP", "WHEAT", WHEAT_STOCK_BATCH]
            wheat_price = market_prices.get("WHEAT", 25)
            cost = wheat_price * WHEAT_STOCK_BATCH
            if me["money"] >= cost:
                market.append(["BUY_PRODUCT", "WHEAT", WHEAT_STOCK_BATCH])
                _track_spend(track, "spent_wheat", cost)
            return ["PASS"]
        if not tile["cared_today"]:
            return ["CARE"]
        if tile.get("fertilizer_available"):
            return ["COLLECT_FERTILIZER"]
        if tile["yield_units"] > 0:
            return ["HARVEST"]
    return ["PASS"]


def _hand_animal_op(me, inv, shed, pos, animal, market, track, target, market_prices):
    info = ANIMAL_INFO[animal]
    structure = info["structure"]
    build_op = "BUILD_COOP" if structure == "COOP" else "BUILD_PASTURE"
    tx, ty = target
    tile = me["tiles"][ty][tx]
    at_target = tuple(pos) == target
    at_shed = _shed_adjacent(pos)

    if tile is None:
        return [build_op] if at_target else _step_toward(pos, target)

    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") is None:
        if inv.get(animal, 0) > 0:
            return ["PLACE", animal] if at_target else _step_toward(pos, target)
        if shed.get(animal, 0) > 0:
            return ["PICKUP", animal, 1] if at_shed else _step_toward(pos, SHED_WAYPOINT)
        if me["money"] >= info["buy_cost"]:
            market.append(["BUY_ANIMAL", animal, 1])
            _track_spend(track, "spent_animal", info["buy_cost"])
        return ["PASS"]

    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") == animal:
        if not tile["fed_today"]:
            if inv.get("WHEAT", 0) > 0:
                return ["FEED"] if at_target else _step_toward(pos, target)
            if shed.get("WHEAT", 0) > 0:
                return ["PICKUP", "WHEAT", WHEAT_STOCK_BATCH] if at_shed else _step_toward(pos, SHED_WAYPOINT)
            wheat_price = market_prices.get("WHEAT", 25)
            cost = wheat_price * WHEAT_STOCK_BATCH
            if me["money"] >= cost:
                market.append(["BUY_PRODUCT", "WHEAT", WHEAT_STOCK_BATCH])
                _track_spend(track, "spent_wheat", cost)
            return _step_toward(pos, SHED_WAYPOINT) if not at_shed else ["PASS"]
        if not tile["cared_today"]:
            return ["CARE"] if at_target else _step_toward(pos, target)
        if tile.get("fertilizer_available"):
            return ["COLLECT_FERTILIZER"] if at_target else _step_toward(pos, target)
        if tile["yield_units"] > 0:
            return ["HARVEST"] if at_target else _step_toward(pos, target)
    return ["PASS"]


def make_agent(crop, farmer_animal="COW", extra_animals=None, wait_days=None,
               track=None, max_seed_stock=None, target_quadrants=2,
               transition_day=8, transition_money=None, operating_reserve=1000):
    extra_animals = list(extra_animals or [])
    extra_animals = extra_animals[:len(HAND_ANIMAL_TILES)]
    target_quadrants = max(1, min(4, target_quadrants))
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    harvest_wait = wait_days if wait_days is not None else info["max_yield_day"]

    reserved_nw_tiles = {FARMER_ANIMAL_TILE, *HAND_ANIMAL_TILES[:len(extra_animals)]}
    managed_pools = []
    for index, pool in enumerate(QUADRANT_POOLS[:target_quadrants]):
        if index == 0:
            managed_pools.append([tile for tile in pool if tile not in reserved_nw_tiles])
        else:
            managed_pools.append(list(pool))
    all_crop_tiles = [tile for pool in managed_pools for tile in pool]
    if max_seed_stock is None:
        max_seed_stock = data_driven_seed_cap(all_crop_tiles)

    if track is None:
        track = {}
    track.setdefault("spent_total", 0.0)
    track.setdefault("spent_crop", 0.0)
    track.setdefault("spent_animal", 0.0)
    track.setdefault("spent_wheat", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("units_sold_by_product", {})
    track.setdefault("hire_spent", 0.0)
    track.setdefault("land_buys_ordered", 0)
    track.setdefault("money_by_day", {})
    track.setdefault("phase_by_day", {})

    herd = [farmer_animal] + extra_animals

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]
        market_prices = obs["market"]["prices"]
        track["money_by_day"][day] = me["money"]

        transitioning = day >= transition_day
        if transition_money is not None and me["money"] >= transition_money:
            transitioning = True
        track["phase_by_day"][day] = "hybrid" if transitioning else "crop"

        market = []
        unlocked_count = len(me["unlocked_quadrants"])
        will_unlock = 0
        if unlocked_count < target_quadrants:
            next_land_cost = LAND_PRICES[unlocked_count - 1]
            if me["money"] >= next_land_cost + operating_reserve:
                market.append(["BUY_LAND"])
                will_unlock = 1
                track["land_buys_ordered"] += 1

        unlocked_after_orders = min(target_quadrants, unlocked_count + will_unlock)
        active_pools = managed_pools[:unlocked_after_orders]
        active_tiles = [tile for pool in active_pools for tile in pool]

        desired_crop_hands = max(0, unlocked_after_orders - (0 if transitioning else 1))
        desired_animal_hands = len(extra_animals) if transitioning else 0
        desired_hands = desired_crop_hands + desired_animal_hands
        hires_needed = max(0, desired_hands - len(me["hands"]))
        for _ in range(hires_needed):
            market.append(["HIRE"])
        if hires_needed:
            track["hire_spent"] += hires_needed

        _sell_from_shed(private["shed"], crop, herd, market, track)

        seeds = private["seeds"].get(crop, 0)
        empty_tiles = sum(1 for (x, y) in active_tiles if me["tiles"][y][x] is None)
        room = max_seed_stock - seeds
        if room > 0 and empty_tiles > 0 and me["money"] >= seed_cost:
            per_turn_cap = 4 if unlocked_after_orders > 1 else 3
            n = min(room, empty_tiles, per_turn_cap)
            market.append(["BUY_SEED", crop, n])
            _track_spend(track, "spent_crop", seed_cost * n)
            track["seeds_bought"] += n

        farmer_inv = private["inventories"][0] if private["inventories"] else {}
        if transitioning:
            farmer_op = _farmer_animal_op(
                me, farmer_inv, private["shed"], me["farmer"], farmer_animal, market, track, market_prices
            )
        else:
            farmer_op = next_op_for_crop(
                me, managed_pools[0], me["farmer"], day, crop, harvest_wait, seeds
            )

        crop_pools_for_hands = active_pools if transitioning else active_pools[1:]
        hands_ops = []
        for index, hand_pos in enumerate(me["hands"]):
            hand_inv = private["inventories"][index + 1] if len(private["inventories"]) > index + 1 else {}
            if index < len(crop_pools_for_hands):
                hands_ops.append(
                    next_op_for_crop(
                        me,
                        crop_pools_for_hands[index],
                        hand_pos,
                        day,
                        crop,
                        harvest_wait,
                        seeds,
                    )
                )
                continue
            animal_index = index - len(crop_pools_for_hands)
            if transitioning and animal_index < len(extra_animals):
                hands_ops.append(
                    _hand_animal_op(
                        me,
                        hand_inv,
                        private["shed"],
                        hand_pos,
                        extra_animals[animal_index],
                        market,
                        track,
                        HAND_ANIMAL_TILES[animal_index],
                        market_prices,
                    )
                )
                continue
            hands_ops.append(["PASS"])

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
