"""Agent factory: buy/plant/water/harvest/sell a single crop on one tile, forever.

Farmer stays at (4,4) -- unlocked from the start and shed-adjacent, so no
movement is needed: PLANT/WATER/HARVEST act on the tile, and harvested produce
auto-drops into the shed at end of day for SELL to draw from.
"""

CROP_INFO = {
    "WHEAT":      {"seed_cost": 10,  "first_yield_day": 2,  "max_yield_day": 4,  "ongoing": False},
    "CARROT":     {"seed_cost": 20,  "first_yield_day": 2,  "max_yield_day": 3,  "ongoing": False},
    "TOMATO":     {"seed_cost": 50,  "first_yield_day": 8,  "max_yield_day": 11, "ongoing": True},
    "STRAWBERRY": {"seed_cost": 100, "first_yield_day": 10, "max_yield_day": 16, "ongoing": True},
    "MELON":      {"seed_cost": 80,  "first_yield_day": 10, "max_yield_day": 10, "ongoing": False},
}

TILE = (4, 4)


def make_agent(crop, track=None):
    """track: optional dict the caller can inspect after the run for stats."""
    info = CROP_INFO[crop]
    seed_cost = info["seed_cost"]
    first_yield_day = info["first_yield_day"]

    if track is None:
        track = {}
    track.setdefault("spent", 0.0)
    track.setdefault("revenue", 0.0)
    track.setdefault("seeds_bought", 0)
    track.setdefault("units_sold", 0)
    track.setdefault("money_by_day", {})

    def agent(obs):
        player = obs["player"]
        me = obs["farms"][player]
        private = obs["private"]
        day = obs["day"]

        track["money_by_day"][day] = me["money"]

        x, y = TILE
        tile = me["tiles"][y][x]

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
            if not tile["watered_today"]:
                farmer_op = ["WATER"]
            elif age >= first_yield_day and tile["yield_units"] > 0:
                farmer_op = ["HARVEST"]

        return {"farmer": farmer_op, "hands": [], "market": market}

    agent.track = track
    return agent
