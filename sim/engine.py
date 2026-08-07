"""Standalone turn engine: orchestrates sim/mechanics.py's per-farm/market/
town functions the same way the real environment's interpreter() does, but
operating on plain dicts + an explicit config instead of the
kaggle_environments framework's Struct-wrapped state/env objects.

Always 2 players (this game has no other player count).

    game_state = {
        "step": int, "day": int, "hour": int,
        "farms": [farm0, farm1],
        "privates": [private0, private1],
        "market": {...}, "town": {...},
    }
    config = {"boardSize": 10, "startingMoney": 3000, "seed": <int>, ...}
      (same keys as env.configuration; "seed" must be set explicitly here --
      unlike the real env, this sim never resolves/persists a random one)
"""
import copy
import random

from . import mechanics as mech


def _get(cfg, key, default):
    if isinstance(cfg, dict):
        return cfg.get(key, default)
    return getattr(cfg, key, default)


def new_game(config):
    board_size = int(_get(config, "boardSize", 10))
    starting_money = int(_get(config, "startingMoney", 3000))
    market_overrides = _get(config, "marketParams", None)
    resolved_params = mech._resolve_market_params(market_overrides) if market_overrides else None
    return {
        "step": 0, "day": 0, "hour": 0,
        "farms": [mech._new_farm(board_size, starting_money) for _ in range(2)],
        "privates": [mech._new_private() for _ in range(2)],
        "market": mech._new_market(resolved_params),
        "town": mech._new_town(),
    }


def _process_market(game_state, actions, config):
    market = game_state["market"]
    farms = game_state["farms"]
    privates = game_state["privates"]
    board_size = int(_get(config, "boardSize", 10))
    max_orders = max(1, int(_get(config, "maxMarketOrdersPerTurn", 10)))
    hire_mult = int(_get(config, "farmHandCostMult", mech.FARM_HAND_COST_MULT))
    shed_capacity = int(_get(config, "shedCapacity", 100))

    queues = []
    for action in actions:
        m = action.get("market", []) if isinstance(action, dict) else []
        q = list(m) if isinstance(m, list) else []
        queues.append(q[:max_orders])

    max_len = max((len(q) for q in queues), default=0)
    for i in range(max_len):
        order_states = [mech._parse_order(q[i]) if i < len(q) else None for q in queues]

        for player_id, ostate in enumerate(order_states):
            if ostate is None:
                continue
            op = ostate["type"]
            if op == "HIRE":
                mech.do_hire(farms[player_id], privates[player_id], board_size, hire_mult)
                order_states[player_id] = None
            elif op == "BUY_LAND":
                mech.do_buy_land(farms[player_id], board_size)
                order_states[player_id] = None

        idx_esc = 0
        while True:
            idx_esc += 1
            if idx_esc >= 100_000:
                break
            quoted = [None, None]
            for player_id, ostate in enumerate(order_states):
                if ostate is None or ostate["remaining"] <= 0:
                    continue
                op, item = ostate["type"], ostate["item"]
                if op == "SELL" and item in mech.PRODUCTS:
                    quoted[player_id] = ("SELL", item, mech.market_price(item, market["inventory"][item], market.get("params")), ostate)
                elif op == "BUY_PRODUCT" and item in ("WHEAT", "FERTILIZER"):
                    quoted[player_id] = ("BUY_PRODUCT", item, mech.market_price(item, market["inventory"][item] - 1, market.get("params")), ostate)
                elif op == "BUY_SEED" and item in mech.CROPS:
                    quoted[player_id] = ("BUY_SEED", item, mech.CROPS[item]["seed"], ostate)
                elif op == "BUY_ANIMAL" and item in mech.ANIMALS:
                    quoted[player_id] = ("BUY_ANIMAL", item, mech.ANIMALS[item]["cost"], ostate)
                else:
                    order_states[player_id] = None

            if all(q is None for q in quoted):
                break

            committed_any = False
            for player_id, q in enumerate(quoted):
                if q is None:
                    continue
                op, item, price, ostate = q
                if mech._commit_unit(op, item, price, farms[player_id], privates[player_id], market, shed_capacity):
                    ostate["remaining"] -= 1
                    committed_any = True
                else:
                    order_states[player_id] = None

            if not committed_any:
                break

        mech._refresh_prices(market)


def _town_consume(game_state, config, step_num):
    market, town = game_state["market"], game_state["town"]
    shop_interval = max(1, int(_get(config, "townShopSellInterval", 4)))
    center_interval = max(1, int(_get(config, "townCenterSellInterval", 12)))
    turns_per_day = max(1, int(_get(config, "turnsPerDay", 24)))
    day = step_num // turns_per_day

    if step_num % shop_interval == 0:
        for shop_name in town.get("unlocked_shops", []):
            products = mech.SHOPS[shop_name]
            multiplier = 2 if len(products) == 1 else 1
            for item in products:
                market["inventory"][item] -= multiplier

    if step_num % center_interval == 0:
        center_mult = next(m for threshold, m in mech.TOWN_CENTER_DEMAND_SCHEDULE if day >= threshold)
        for item in mech.TOWN_CENTER_PRODUCTS:
            market["inventory"][item] -= center_mult

    mech._refresh_prices(market)


def _end_of_day(game_state, config, day, seed):
    board_size = int(_get(config, "boardSize", 10))
    turns_per_day = max(1, int(_get(config, "turnsPerDay", 24)))
    weed_chance = float(_get(config, "weedSpawnChance", 0.005))
    shed_cap = int(_get(config, "shedCapacity", 100))
    shop_interval = max(1, int(_get(config, "townShopUnlockInterval", 3)))

    rng = random.Random((seed * 1_000_003) ^ day)

    for player_id, farm in enumerate(game_state["farms"]):
        private = game_state["privates"][player_id]
        mech.daily_refresh_plants(farm, day, turns_per_day)
        mech.daily_refresh_animals(farm, day)
        mech.spawn_weeds(farm, board_size, weed_chance, rng)
        mech.drop_inventories_to_shed(private, shed_cap)
        farm["farmer"] = list(mech._default_spawn(board_size))
        farm["hands"] = []
        farm["hires_today"] = 0
        private["inventories"] = [{}]

    next_day = day + 1
    town = game_state["town"]
    if next_day > 0 and next_day % shop_interval == 0:
        remaining = [s for s in mech.SHOPS if s not in town["unlocked_shops"]]
        if remaining:
            choice = rng.choice(sorted(remaining))
            town["unlocked_shops"].append(choice)


def step(game_state, actions, config):
    """actions: [action_p0, action_p1], each {"farmer": [...], "hands": [[...],...], "market": [[...],...]}.
    Mutates and returns game_state. NOTE: unlike the real engine, this never
    marks a terminal DONE state -- callers decide how many turns to roll out
    and read game_state["farms"][i]["money"] at whatever point they need."""
    turns_per_day = max(1, int(_get(config, "turnsPerDay", 24)))
    board_size = int(_get(config, "boardSize", 10))
    shed_capacity = int(_get(config, "shedCapacity", 100))
    seed = int(_get(config, "seed", 0))

    step_num = game_state["step"]
    day = step_num // turns_per_day

    for i, action in enumerate(actions):
        farmer_action = action.get("farmer", ["PASS"]) if isinstance(action, dict) else ["PASS"]
        hands_actions = action.get("hands", []) if isinstance(action, dict) else []
        if not isinstance(hands_actions, list):
            hands_actions = []

        unit_actions = [farmer_action, *hands_actions]
        plant_demand = {}
        for a in unit_actions:
            if isinstance(a, list) and len(a) >= 2 and a[0] == "PLANT":
                plant_demand[a[1]] = plant_demand.get(a[1], 0) + 1
        seeds = game_state["privates"][i].get("seeds", {})
        blocked = {crop for crop, n in plant_demand.items() if n > seeds.get(crop, 0)}

        def _allowed(a):
            if isinstance(a, list) and len(a) >= 2 and a[0] == "PLANT" and a[1] in blocked:
                return ["PASS"]
            return a

        mech.apply_unit_action(game_state["farms"][i], game_state["privates"][i], 0,
                                _allowed(farmer_action), board_size, day, turns_per_day, shed_capacity)
        for h_idx, hand_action in enumerate(hands_actions):
            mech.apply_unit_action(game_state["farms"][i], game_state["privates"][i], h_idx + 1,
                                    _allowed(hand_action), board_size, day, turns_per_day, shed_capacity)

    _process_market(game_state, actions, config)
    _town_consume(game_state, config, step_num)
    for farm in game_state["farms"]:
        mech.decay_plants(farm, step_num)
    if (step_num + 1) % turns_per_day == 0:
        _end_of_day(game_state, config, day, seed)

    next_step = step_num + 1
    game_state["step"] = next_step
    game_state["day"] = next_step // turns_per_day
    game_state["hour"] = next_step % turns_per_day
    return game_state


def rollout(game_state, config, action_plan, snapshot_every=1):
    """action_plan: list of [action_p0, action_p1] pairs, one per turn.
    Returns a list of deep-copied game_state snapshots (including the
    starting state), taken every `snapshot_every` turns (always includes
    the final turn) -- deep-copying every turn is wasted work for a long
    rollout where only the final state matters."""
    states = [copy.deepcopy(game_state)]
    for i, actions in enumerate(action_plan):
        game_state = step(game_state, actions, config)
        is_last = i == len(action_plan) - 1
        if is_last or (i + 1) % snapshot_every == 0:
            states.append(copy.deepcopy(game_state))
    return states
