"""Shared greedy nearest-tile-need movement, extracted from what
quadrant_crop.py and multi_worker_crop.py had each independently written
(near-verbatim duplicates) -- Phase 5/6 flagged this as owed. Given a set of
managed tiles and a crop, find the nearest tile needing action (water >
harvest > plant priority) and return either the movement step toward it or
the in-place action.

Lives under my_agents/, not planner/, on purpose: it's used by (and belongs
next to) the my_agents/ policy modules, not by planner/'s strategy-selection
layer, which only ever calls whole policies, never individual movement
steps. See the Phase 7 commit message for the fuller architecture note.

Pure extraction, no behavior change -- validated by the existing
tests/test_sim_matches_env.py scenarios, which already exercise both
callers.
"""


def crop_tile_need(tile, day, crop, harvest_wait):
    """Priority number (lower = more urgent) or None if no action needed."""
    if tile is None:
        return 2  # plantable
    if isinstance(tile, dict) and tile.get("kind") == "PLANT" and tile.get("crop") == crop:
        age = day - tile["planted_day"]
        if not tile["watered_today"]:
            return 0  # most urgent: avoid weed
        if tile["yield_units"] > 0 and age >= harvest_wait:
            return 1  # harvest
    return None


def next_op_for_crop(me, tiles, pos, day, crop, harvest_wait, seeds_available):
    """Nearest-need greedy step: move toward the most urgent managed tile, or
    act on it if already standing there."""
    fx, fy = pos
    candidates = []
    for (x, y) in tiles:
        need = crop_tile_need(me["tiles"][y][x], day, crop, harvest_wait)
        if need is not None and not (need == 2 and seeds_available == 0):
            dist = abs(x - fx) + abs(y - fy)
            candidates.append((need, dist, x, y))
    if not candidates:
        return ["PASS"]
    candidates.sort()
    _, _, tx, ty = candidates[0]
    if (tx, ty) == (fx, fy):
        tile = me["tiles"][fy][fx]
        if tile is None:
            return ["PLANT", crop]
        if not tile["watered_today"]:
            return ["WATER"]
        return ["HARVEST"]
    if tx != fx:
        return ["EAST"] if tx > fx else ["WEST"]
    return ["SOUTH"] if ty > fy else ["NORTH"]
