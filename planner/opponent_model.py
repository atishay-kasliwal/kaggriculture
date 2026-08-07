"""Infer what the opponent is likely doing from their PUBLIC farm state
(tiles, positions -- README: "Players are unable to see the state of the
other's shed, but can see the state of their opponent's farm"), and build a
policy that mimics it for use as the opponent side of simulated rollouts in
sim/value.py, replacing the passive/idle assumption Phase 1-8 used
throughout.

Deliberately NOT a hand-built "discount the price by X% if opponent looks
big" formula: since the market in a rollout is genuinely shared between two
simulated players (sim/engine.py processes both players' orders against the
same market dict), running the opponent's mimicked policy alongside a
candidate makes their likely future selling show up as real price pressure
inside the simulation itself. The supply-shock effect and the "favor
resources the opponent is under-investing in" effect both fall out of that
for free -- they don't need to be separately modeled.
"""
from collections import Counter

from sim.mechanics import CROPS, ANIMALS
from my_agents.quadrant_crop import make_agent as make_quadrant_agent, QUADRANT_TILES, NE_TILES
from my_agents.animal_loop import make_agent as make_animal_agent
from my_agents.dual_worker_animal import make_agent as make_dual_animal_agent
from my_agents.multi_worker_crop import make_agent as make_multi_agent

PASS_ACTION = {"farmer": ["PASS"], "hands": [], "market": []}


def _tiles_for_quadrants(unlocked_quadrants):
    """SW/SE aren't modeled -- no SW_TILES/SE_TILES constants exist anywhere
    in this codebase yet (none of the current candidates buy that much
    land), so an opponent who somehow has SW/SE gets approximated as NW(+NE)
    only. Acceptable gap for now, not a silent one."""
    tiles = list(QUADRANT_TILES)  # NW is always unlocked
    if "NE" in unlocked_quadrants:
        tiles = tiles + NE_TILES
    return tiles


def infer_opponent_focus(opponent_farm):
    """Scan the opponent's visible tiles; return ("CROP", name) or
    ("ANIMAL", name) for whichever they have the most tiles/structures of,
    or None if their farm gives no signal (empty, or all weeds/structures
    with nothing placed). Animals win ties over crops since one
    animal-tile keeps producing indefinitely -- a stronger signal of
    committed strategy than one crop-tile that might just be starting out."""
    crop_counts = Counter()
    animal_counts = Counter()
    for row in opponent_farm["tiles"]:
        for tile in row:
            if not isinstance(tile, dict):
                continue
            if tile.get("kind") == "PLANT" and tile.get("crop") in CROPS:
                crop_counts[tile["crop"]] += 1
            elif tile.get("animal") in ANIMALS:
                animal_counts[tile["animal"]] += 1
            elif tile.get("kind") == "COOP":
                animal_counts["GOOSE"] += 0.5
            elif tile.get("kind") == "PASTURE":
                animal_counts["COW"] += 0.5

    best_crop = crop_counts.most_common(1)[0] if crop_counts else (None, 0)
    best_animal = animal_counts.most_common(1)[0] if animal_counts else (None, 0)
    if best_animal[1] == 0 and best_crop[1] == 0:
        return None
    if best_crop[1] > 0 and best_animal[1] > 0:
        if best_crop[1] >= best_animal[1] or best_animal[0] == "GOOSE":
            return ("CROP", best_crop[0])
    if best_animal[1] >= best_crop[1] and best_animal[0] is not None:
        return ("ANIMAL", best_animal[0])
    return ("CROP", best_crop[0])


def mimic_opponent_policy(opponent_farm):
    """Best-effort continuation policy for the opponent: 'probably keeps
    doing what they're visibly already doing.' Falls back to idle if their
    farm gives no signal yet (e.g. day 0, before anyone's planted
    anything).

    CROP opponents are mimicked with the multi-tile quadrant_crop agent
    (across their actual unlocked tiles), not a single-fixed-tile agent --
    a single-tile mimicry is fragile to exactly that one tile being a weed
    at the moment being modeled from. Caught by direct debugging: an
    opponent's tile (4,4) happened to be a WEED, and single_crop_loop's
    agent has no DIG logic (nothing in this codebase does -- a latent gap
    since Phase 1 that never mattered until a single-tile mimicry got
    unlucky), so it silently PASSed forever and produced a completely
    inert "opponent" in every simulated rollout -- confirmed by
    tools/validate_opponent_model.py showing exactly zero difference
    between modeled and idle rollouts before this fix."""
    focus = infer_opponent_focus(opponent_farm)
    if focus is None:
        return lambda obs: PASS_ACTION
    kind, name = focus
    if kind == "ANIMAL":
        visible_workers = len(opponent_farm.get("hands", []))
        if visible_workers > 0:
            extra_animals = [name] * max(0, visible_workers - 1)
            return make_dual_animal_agent(name, animal_b=name, extra_animals=extra_animals)
        return make_animal_agent(name)
    wait = CROPS[name]["max_yield_day"]
    unlocked_quadrants = opponent_farm.get("unlocked_quadrants", ["NW"])
    visible_workers = len(opponent_farm.get("hands", []))
    if len(unlocked_quadrants) > 1 or visible_workers > 0:
        target_quadrants = max(2, min(4, max(len(unlocked_quadrants), visible_workers + 1)))
        return make_multi_agent(name, wait_days=wait, target_quadrants=target_quadrants)
    tiles = _tiles_for_quadrants(unlocked_quadrants)
    return make_quadrant_agent(name, wait_days=wait, tiles=tiles)
