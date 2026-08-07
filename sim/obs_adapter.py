"""Convert between a sim game_state and the observation shape the real
environment hands to agent(obs), in both directions:

  to_obs   -- lets any Phase 1/2 agent function run unmodified as a policy
              inside the simulator (used by sim/value.py's rollouts).
  from_obs -- lets a live agent (Phase 5's planner) seed a simulated rollout
              from the REAL game's current state, not just a fresh sim game.
"""
import copy

from . import mechanics as mech


def to_obs(game_state, player):
    return {
        "step": game_state["step"],
        "player": player,
        "day": game_state["day"],
        "hour": game_state["hour"],
        "farms": game_state["farms"],
        "market": game_state["market"],
        "town": game_state["town"],
        "private": game_state["privates"][player],
    }


def from_obs(obs):
    """Reconstruct a game_state from a real agent's observation. `farms`/
    `market`/`town` are public and copied exactly; the calling player's
    `private` is real. The OPPONENT's private (shed/seeds/inventories) is
    genuinely hidden from us -- Phase 5 assumes the opponent is inactive
    during lookahead (matches how Phase 1-4 validated everything against a
    passive opponent); Phase 9 is where real opponent modeling belongs."""
    me = obs["player"]
    other = 1 - me
    privates = [None, None]
    privates[me] = copy.deepcopy(dict(obs["private"]))
    privates[other] = mech._new_private()
    return {
        "step": obs["step"],
        "day": obs["day"],
        "hour": obs["hour"],
        "farms": copy.deepcopy([dict(f) for f in obs["farms"]]),
        "privates": privates,
        "market": copy.deepcopy(dict(obs["market"])),
        "town": copy.deepcopy(dict(obs["town"])),
    }
