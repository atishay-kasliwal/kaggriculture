"""Agent factory: buy/plant/water/harvest/sell a single crop on one tile, forever.

Farmer stays at (4,4) -- unlocked from the start and shed-adjacent, so no
movement is needed: PLANT/WATER/HARVEST/FERTILIZE act on the tile, PICKUP
works (shed-adjacent), and harvested produce auto-drops into the shed at end
of day for SELL to draw from.
"""

# bonus_start: age at which the one-time-crop watering-bonus window begins
# (README: "starting at half the plant's max_yield_day, rounded up" --
# except melon, which the docs explicitly override to age 6).
CROP_INFO = {
    "WHEAT":      {"seed_cost": 10,  "first_yield_day": 2,  "max_yield_day": 4,  "bonus_start": 2,  "ongoing": False},
    "CARROT":     {"seed_cost": 20,  "first_yield_day": 2,  "max_yield_day": 3,  "bonus_start": 2,  "ongoing": False},
    "TOMATO":     {"seed_cost": 50,  "first_yield_day": 8,  "max_yield_day": 11, "bonus_start": None, "ongoing": True},
    "STRAWBERRY": {"seed_cost": 100, "first_yield_day": 10, "max_yield_day": 16, "bonus_start": None, "ongoing": True},
    "MELON":      {"seed_cost": 80,  "first_yield_day": 10, "max_yield_day": 12, "bonus_start": 6,  "ongoing": False},
}

FERTILIZER_COST = 100  # base price fallback only -- the live market quote is used when available (see wants_fertilize below)
TILE = (4, 4)


def make_agent(crop, track=None, wait_days=None, fertilize=False):
    """
    wait_days: for one-time crops, age to wait for (via WATER) before HARVEST.
               None -> harvest as soon as first_yield_day is reached (old default).
    fertilize: keep the plant's fertilized_until_day rolling during the bonus
               window (one-time crops) or on every scheduled production
               (ongoing crops), via BUY_PRODUCT -> PICKUP -> FERTILIZE.
    track: optional dict the caller can inspect after the run for stats.
    """
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    first_yield_day = info["first_yield_day"]
    ongoing = info["ongoing"]
    harvest_wait = wait_days if wait_days is not None else first_yield_day

    if track is None:
        track = {}
    track.setdefault("spent", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("fertilizer_bought", 0)
    track.setdefault("money_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]

        track["money_by_day"][day] = me["money"]

        x, y = TILE
        tile = me["tiles"][y][x]
        farmer_inv = private["inventories"][0] if private["inventories"] else {}

        market = []
        seeds = private["seeds"].get(crop, 0)
        if seeds == 0 and tile is None and me["money"] >= seed_cost:
            market.append(["BUY_SEED", crop, 1])
            track["spent"] += seed_cost
            track["seeds_bought"] += 1

        shed_qty = private["shed"].get(crop, 0)
        if shed_qty > 0:
            market.append(["SELL", crop, shed_qty])
            track["units_sold"] += shed_qty

        farmer_op = ["PASS"]

        if tile is None and seeds > 0:
            farmer_op = ["PLANT", crop]

        elif isinstance(tile, dict) and tile.get("kind") == "PLANT":
            age = day - tile["planted_day"]

            wants_fertilize = (
                fertilize
                and tile["yield_units"] < 90  # avoid pointless spend once near-capped
                and tile.get("fertilized_until_day", -1) < day
                and (
                    (info["bonus_start"] is not None and age >= info["bonus_start"])
                    if not ongoing else True
                )
            )

            if not tile["watered_today"]:
                farmer_op = ["WATER"]
            elif wants_fertilize and farmer_inv.get("FERTILIZER", 0) > 0:
                farmer_op = ["FERTILIZE"]
            elif wants_fertilize and private["shed"].get("FERTILIZER", 0) > 0:
                farmer_op = ["PICKUP", "FERTILIZER", 1]
            elif wants_fertilize and me["money"] >= obs["market"]["prices"].get("FERTILIZER", FERTILIZER_COST):
                # FERTILIZER is market-priced, not fixed -- use the live quote
                # for both the affordability check and the tracked spend
                # (Phase 8: FERTILIZER_COST was previously used for both,
                # which is fine as a rough gate but made track["spent"], and
                # therefore every downstream revenue/profit calculation, only
                # approximately right whenever the price had actually moved).
                live_price = obs["market"]["prices"].get("FERTILIZER", FERTILIZER_COST)
                market.append(["BUY_PRODUCT", "FERTILIZER", 1])
                track["spent"] += live_price
                track["fertilizer_bought"] += 1
            elif tile["yield_units"] > 0 and (ongoing or age >= harvest_wait):
                farmer_op = ["HARVEST"]

        return {"farmer": farmer_op, "hands": [], "market": market}

    agent.track = track
    return agent
