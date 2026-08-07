"""Reactive safety net, layered onto whatever the active strategy decides:
if a unit is standing on a plant/animal one missed day away from becoming a
weed/escaping (consecutive_unwatered/consecutive_unfed >= 1) and the active
policy's action for that unit isn't already WATER/FEED, override it. This
is what actually closes the "switching strategies leaves orphaned tiles"
gap Phase 5/6 flagged as a known limitation -- a newly-adopted policy only
recognizes its OWN crop/animal type, so a leftover tile from a previous
strategy is otherwise invisible to it until it silently decays.

Scoped deliberately: this only rescues a tile a unit is already standing on
-- it does not redirect movement toward a distant at-risk tile, since that
would require the same kind of multi-tile path-planning the active policy
itself does, and risks fighting the active policy for tile ownership every
turn (a worker pulled off its own tiles to go rescue someone else's
abandoned crop is a net loss most of the time). If replan-driven strategy
switching turns out to be frequent in practice (tools/run_planner_
headtohead.py's replan history is where to check), the more complete fix is
routing switched-away-from tiles through one final DIG pass on the old
strategy's last turn, not chasing them here.
"""


def _needs_rescue(tile):
    if not isinstance(tile, dict):
        return None
    if tile.get("kind") == "PLANT" and tile.get("consecutive_unwatered", 0) >= 1 and not tile.get("watered_today", False):
        return "WATER"
    if "animal" in tile and tile.get("consecutive_unfed", 0) >= 1 and not tile.get("fed_today", False):
        return "FEED"
    return None


def _rescue_op(me, pos):
    x, y = pos
    op = _needs_rescue(me["tiles"][y][x])
    return [op] if op else None


def apply_emergency_override(action, me):
    """action: the active policy's {"farmer": [...], "hands": [...], "market": [...]}."""
    farmer_op = list(action.get("farmer", ["PASS"]))
    rescue = _rescue_op(me, me["farmer"])
    if rescue and farmer_op[0] not in ("WATER", "FEED"):
        farmer_op = rescue

    policy_hands_ops = action.get("hands", [])
    hands_ops = []
    for i, hand_pos in enumerate(me.get("hands", [])):
        op = list(policy_hands_ops[i]) if i < len(policy_hands_ops) and policy_hands_ops[i] else ["PASS"]
        rescue = _rescue_op(me, hand_pos)
        if rescue and op[0] not in ("WATER", "FEED"):
            op = rescue
        hands_ops.append(op)

    new_action = dict(action)
    new_action["farmer"] = farmer_op
    new_action["hands"] = hands_ops
    return new_action
