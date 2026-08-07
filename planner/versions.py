"""Stable planner specifications used by the local research ladder.

V2 is the validated 50-seed champion. Its candidate list is explicit so
future edits to planner.candidates.default_candidates do not silently alter
the benchmark. Shared engine bug fixes still apply to every version.
"""
from my_agents.animal_loop import ANIMAL_INFO, make_agent as make_animal_agent
from my_agents.dual_worker_animal import make_agent as make_herd_agent
from my_agents.multi_worker_crop import make_agent as make_multi_agent
from my_agents.quadrant_crop import QUADRANT_TILES, make_agent as make_quadrant_agent
from my_agents.single_crop_loop import CROP_INFO, make_agent as make_crop_agent
from planner.executor import make_planner_agent


def _dual_candidates():
    return {
        "dual_COW_COW": lambda: make_herd_agent("COW", animal_b="COW"),
        "dual_COW_SHEEP": lambda: make_herd_agent("COW", animal_b="SHEEP"),
    }


def v1_candidates():
    """The candidate pool immediately before the validated labor expansion."""
    candidates = {}
    for crop, info in CROP_INFO.items():
        wait = info["max_yield_day"]
        candidates[f"single_{crop}"] = lambda crop=crop, wait=wait: make_crop_agent(
            crop, wait_days=wait
        )
        candidates[f"quadrant_{crop}"] = lambda crop=crop, wait=wait: make_quadrant_agent(
            crop, wait_days=wait, tiles=QUADRANT_TILES
        )
    candidates["multi_worker_MELON"] = lambda: make_multi_agent(
        "MELON", wait_days=CROP_INFO["MELON"]["max_yield_day"], target_quadrants=2
    )
    for animal in ANIMAL_INFO:
        candidates[f"animal_{animal}"] = lambda animal=animal: make_animal_agent(animal)
    candidates.update(_dual_candidates())
    return candidates


def v2_candidates():
    """Frozen candidate specification for the 2026-08-07 champion."""
    candidates = {}
    for quadrants in (2, 3, 4):
        candidates[f"multi_worker_MELON_{quadrants}q"] = (
            lambda quadrants=quadrants: make_multi_agent(
                "MELON",
                wait_days=CROP_INFO["MELON"]["max_yield_day"],
                target_quadrants=quadrants,
            )
        )
    candidates.update(_dual_candidates())
    candidates.update({
        "triple_COW_SHEEP_GOOSE": lambda: make_herd_agent(
            "COW", animal_b="SHEEP", extra_animals=["GOOSE"]
        ),
        "triple_COW_COW_SHEEP": lambda: make_herd_agent(
            "COW", animal_b="COW", extra_animals=["SHEEP"]
        ),
        "quad_COW_COW_COW_SHEEP": lambda: make_herd_agent(
            "COW", animal_b="COW", extra_animals=["COW", "SHEEP"]
        ),
        "quad_COW_COW_SHEEP_SHEEP": lambda: make_herd_agent(
            "COW", animal_b="COW", extra_animals=["SHEEP", "SHEEP"]
        ),
    })
    return candidates


VERSIONS = {
    "v1": v1_candidates,
    "v2": v2_candidates,
}


def make_version(name, config):
    try:
        candidates = VERSIONS[name]()
    except KeyError as exc:
        raise ValueError(f"Unknown planner version {name!r}; choose from {sorted(VERSIONS)}") from exc
    return make_planner_agent(config, candidates=candidates)
