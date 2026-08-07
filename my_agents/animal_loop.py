"""Agent factory: buy/house/feed/care/harvest a single animal, forever.

Farmer stays at (4,4) -- unlocked from the start and shed-adjacent -- and
builds the coop/pasture there. Feeding requires carrying WHEAT (bought via
BUY_PRODUCT so animal economics stay isolated from crop economics), so the
agent stocks up on a batch of wheat rather than buying one unit per day.
"""

ANIMAL_INFO = {
    "GOOSE": {"buy_cost": 300, "product": "EGG",  "structure": "COOP"},
    "COW":   {"buy_cost": 400, "product": "MILK", "structure": "PASTURE"},
    "SHEEP": {"buy_cost": 500, "product": "WOOL", "structure": "PASTURE"},
}

TILE = (4, 4)
# Not a capital-risk threshold like a seed cap: unlike seeds, unused wheat
# has a real sell-back path (SELL WHEAT), so overbuying here just becomes
# sellable shed inventory rather than sunk cost -- tools/measure_liquidation.py
# confirmed shed inventory always ends up clean. This is purely a batching
# choice: how many days of feed to fetch per PICKUP trip, trading a few
# extra shed-adjacent round-trips against a larger one-time inventory draw.
WHEAT_STOCK_BATCH = 10


def make_agent(animal, track=None, care=True):
    info = ANIMAL_INFO[animal]
    structure = info["structure"]
    product = info["product"]
    build_op = "BUILD_COOP" if structure == "COOP" else "BUILD_PASTURE"

    if track is None:
        track = {}
    track.setdefault("spent_animal", 0.0)
    track.setdefault("spent_wheat", 0.0)
    track.setdefault("units_sold", 0)
    track.setdefault("fertilizer_sold", 0)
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
        shed = private["shed"]

        market = []

        product_qty = shed.get(product, 0)
        if product_qty > 0:
            market.append(["SELL", product, product_qty])
            track["units_sold"] += product_qty

        fert_qty = shed.get("FERTILIZER", 0)
        if fert_qty > 0:
            market.append(["SELL", "FERTILIZER", fert_qty])
            track["fertilizer_sold"] += fert_qty

        farmer_op = ["PASS"]

        # --- one-time setup: build structure, buy + place animal ---
        if tile is None:
            farmer_op = [build_op]
        elif isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") is None:
            animal_in_farmer_inv = farmer_inv.get(animal, 0) > 0
            animal_in_shed = shed.get(animal, 0) > 0
            if animal_in_farmer_inv:
                farmer_op = ["PLACE", animal]
            elif animal_in_shed:
                farmer_op = ["PICKUP", animal, 1]
            elif me["money"] >= info["buy_cost"]:
                market.append(["BUY_ANIMAL", animal, 1])
                track["spent_animal"] += info["buy_cost"]

        # --- steady state: feed / care / collect fertilizer / harvest ---
        elif isinstance(tile, dict) and tile.get("kind") == structure and tile.get("animal") == animal:
            wheat_in_farmer_inv = farmer_inv.get("WHEAT", 0)
            if not tile["fed_today"]:
                if wheat_in_farmer_inv > 0:
                    farmer_op = ["FEED"]
                elif shed.get("WHEAT", 0) > 0:
                    farmer_op = ["PICKUP", "WHEAT", WHEAT_STOCK_BATCH]
                else:
                    wheat_price = obs["market"]["prices"].get("WHEAT", 25)
                    cost = wheat_price * WHEAT_STOCK_BATCH
                    if me["money"] >= cost:
                        market.append(["BUY_PRODUCT", "WHEAT", WHEAT_STOCK_BATCH])
                        track["spent_wheat"] += cost
            elif care and not tile["cared_today"]:
                farmer_op = ["CARE"]
            elif tile.get("fertilizer_available"):
                farmer_op = ["COLLECT_FERTILIZER"]
            elif tile["yield_units"] > 0:
                farmer_op = ["HARVEST"]

        return {"farmer": farmer_op, "hands": [], "market": market}

    agent.track = track
    return agent
