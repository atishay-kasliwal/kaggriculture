"""Candidate strategies planner/search.py chooses between. Each entry is a
zero-arg factory returning a FRESH policy agent -- never a shared instance,
so scoring a candidate inside a simulated rollout can't leak state (e.g. a
`track` dict) into a later real-game invocation of the same strategy.
"""
from my_agents.single_crop_loop import make_agent as make_crop_agent, CROP_INFO
from my_agents.quadrant_crop import make_agent as make_quadrant_agent, QUADRANT_TILES
from my_agents.multi_worker_crop import make_agent as make_multi_agent
from my_agents.animal_loop import make_agent as make_animal_agent, ANIMAL_INFO


def default_candidates():
    """{label: zero-arg factory -> fresh agent(obs) policy}"""
    candidates = {}

    for crop, info in CROP_INFO.items():
        wait = info["max_yield_day"]
        candidates[f"single_{crop}"] = (lambda crop=crop, wait=wait:
                                         make_crop_agent(crop, wait_days=wait))
        candidates[f"quadrant_{crop}"] = (lambda crop=crop, wait=wait:
                                           make_quadrant_agent(crop, wait_days=wait, tiles=QUADRANT_TILES))

    # NW+NE melon scaled with a hired hand -- see Phase 4/5: this beats the
    # single-farmer NW+NE variant by ~$5000/30d, so it's worth having in
    # the candidate pool even though quadrant_MELON alone is already strong.
    candidates["multi_worker_MELON"] = (
        lambda: make_multi_agent("MELON", wait_days=CROP_INFO["MELON"]["max_yield_day"])
    )

    for animal in ANIMAL_INFO:
        candidates[f"animal_{animal}"] = lambda animal=animal: make_animal_agent(animal)

    return candidates
