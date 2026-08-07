"""Agent: farmer tends one animal at the shed-adjacent (4,4) tile (same as
animal_loop.py), a hired hand tends a SECOND animal at a nearby NW tile --
no BUY_LAND needed, since animals only need a coop/pasture on already-
unlocked land. Phase 10 candidate: animals produce indefinitely with almost
no movement overhead once established, so two independent animal
operations might out-earn even multi_worker_MELON's land-expansion play,
without the $1000 NE cost or the crop-tile-cycling overhead
multi_worker_crop.py has to pay.

Deliberate code duplication with animal_loop.py's single-unit logic rather
than a deep refactor of it: the hand's cycle needs an extra shed<->tile
shuttle step animal_loop.py's farmer (already shed-adjacent) never needed,
since HAND_TILE isn't one of the four shed-access tiles. Phase 7 already
spent its refactor budget on path_planner.py; not worth the risk of
touching Phase 1's already-validated single-animal agent for one more
Phase 10 candidate.
"""
from my_agents.animal_loop import ANIMAL_INFO, WHEAT_STOCK_BATCH

FARMER_TILE = (4, 4)   # shed-adjacent -- matches animal_loop.py exactly
HAND_TILE = (3, 4)     # NW, not shed-adjacent -- the hand has to shuttle
SHED_WAYPOINT = (4, 4)  # always-unlocked shed-adjacent tile to fetch from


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


def _farmer_op(me, inv, shed, animal, market, track):
    """Identical logic to animal_loop.py's single-unit agent -- farmer's
    tile is shed-adjacent, so no movement is ever needed."""
    info = ANIMAL_INFO[animal]
    structure = info["structure"]
    build_op = "BUILD_COOP" if structure == "COOP" else "BUILD_PASTURE"
    x, y = FARMER_TILE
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
            track["spent_animal"] += info["buy_cost"]
        return ["PASS"]
    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") == animal:
        if not tile["fed_today"]:
            if inv.get("WHEAT", 0) > 0:
                return ["FEED"]
            if shed.get("WHEAT", 0) > 0:
                return ["PICKUP", "WHEAT", WHEAT_STOCK_BATCH]
            wheat_price = 25
            cost = wheat_price * WHEAT_STOCK_BATCH
            if me["money"] >= cost:
                market.append(["BUY_PRODUCT", "WHEAT", WHEAT_STOCK_BATCH])
                track["spent_wheat"] += cost
            return ["PASS"]
        if not tile["cared_today"]:
            return ["CARE"]
        if tile.get("fertilizer_available"):
            return ["COLLECT_FERTILIZER"]
        if tile["yield_units"] > 0:
            return ["HARVEST"]
    return ["PASS"]


def _hand_op(me, inv, shed, hand_pos, animal, market, track):
    """Same phases as _farmer_op, but every action that would need
    shed-adjacency (PICKUP) or tile-standing (BUILD/PLACE/FEED/CARE/
    COLLECT_FERTILIZER/HARVEST) first checks position and walks there if
    needed."""
    info = ANIMAL_INFO[animal]
    structure = info["structure"]
    build_op = "BUILD_COOP" if structure == "COOP" else "BUILD_PASTURE"
    tx, ty = HAND_TILE
    tile = me["tiles"][ty][tx]
    at_target = tuple(hand_pos) == HAND_TILE
    at_shed = _shed_adjacent(hand_pos)

    if tile is None:
        return [build_op] if at_target else _step_toward(hand_pos, HAND_TILE)

    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") is None:
        if inv.get(animal, 0) > 0:
            return ["PLACE", animal] if at_target else _step_toward(hand_pos, HAND_TILE)
        if shed.get(animal, 0) > 0:
            return ["PICKUP", animal, 1] if at_shed else _step_toward(hand_pos, SHED_WAYPOINT)
        if me["money"] >= info["buy_cost"]:
            market.append(["BUY_ANIMAL", animal, 1])
            track["spent_animal"] += info["buy_cost"]
        return ["PASS"]

    if isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") == animal:
        if not tile["fed_today"]:
            if inv.get("WHEAT", 0) > 0:
                return ["FEED"] if at_target else _step_toward(hand_pos, HAND_TILE)
            if shed.get("WHEAT", 0) > 0:
                return ["PICKUP", "WHEAT", WHEAT_STOCK_BATCH] if at_shed else _step_toward(hand_pos, SHED_WAYPOINT)
            wheat_price = 25
            cost = wheat_price * WHEAT_STOCK_BATCH
            if me["money"] >= cost:
                market.append(["BUY_PRODUCT", "WHEAT", WHEAT_STOCK_BATCH])
                track["spent_wheat"] += cost
            return _step_toward(hand_pos, SHED_WAYPOINT) if not at_shed else ["PASS"]
        if not tile["cared_today"]:
            return ["CARE"] if at_target else _step_toward(hand_pos, HAND_TILE)
        if tile.get("fertilizer_available"):
            return ["COLLECT_FERTILIZER"] if at_target else _step_toward(hand_pos, HAND_TILE)
        if tile["yield_units"] > 0:
            return ["HARVEST"] if at_target else _step_toward(hand_pos, HAND_TILE)
    return ["PASS"]


def make_agent(animal_a, animal_b=None, track=None):
    """animal_a: farmer's animal. animal_b: hand's animal (defaults to the
    same species as animal_a -- two of the same, doubled up)."""
    animal_b = animal_b or animal_a

    if track is None:
        track = {}
    track.setdefault("spent_animal", 0.0)
    track.setdefault("spent_wheat", 0.0)
    track.setdefault("units_sold", 0)
    track.setdefault("fertilizer_sold", 0)
    track.setdefault("hire_spent", 0.0)
    track.setdefault("money_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]
        track["money_by_day"][day] = me["money"]

        shed = private["shed"]
        farmer_inv = private["inventories"][0] if private["inventories"] else {}

        market = []
        if me["hires_today"] == 0:
            market.append(["HIRE"])
            track["hire_spent"] += 1  # always the day's first hire: fib(0)*mult = 1

        for product in {ANIMAL_INFO[animal_a]["product"], ANIMAL_INFO[animal_b]["product"]}:
            qty = shed.get(product, 0)
            if qty > 0:
                market.append(["SELL", product, qty])
                track["units_sold"] += qty
        fert_qty = shed.get("FERTILIZER", 0)
        if fert_qty > 0:
            market.append(["SELL", "FERTILIZER", fert_qty])
            track["fertilizer_sold"] += fert_qty

        farmer_op = _farmer_op(me, farmer_inv, shed, animal_a, market, track)

        hands_ops = []
        if me["hands"]:
            hand_inv = private["inventories"][1] if len(private["inventories"]) > 1 else {}
            hands_ops = [_hand_op(me, hand_inv, shed, me["hands"][0], animal_b, market, track)]

        return {"farmer": farmer_op, "hands": hands_ops, "market": market}

    agent.track = track
    return agent
