"""Convert a sim game_state into the same observation shape the real
environment hands to agent(obs) -- so any Phase 1/2 agent function (or a
future Phase 5/7 policy) can run unmodified against the simulator."""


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
