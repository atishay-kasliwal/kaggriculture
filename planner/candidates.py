"""Candidate strategies planner/search.py chooses between. Each entry is a
zero-arg factory returning a FRESH policy agent -- never a shared instance,
so scoring a candidate inside a simulated rollout can't leak state (e.g. a
`track` dict) into a later real-game invocation of the same strategy.
"""
from my_agents.single_crop_loop import make_agent as make_crop_agent, CROP_INFO
from my_agents.quadrant_crop import make_agent as make_quadrant_agent, QUADRANT_TILES
from my_agents.multi_worker_crop import make_agent as make_multi_agent
from my_agents.animal_loop import make_agent as make_animal_agent, ANIMAL_INFO
from my_agents.dual_worker_animal import make_agent as make_dual_animal_agent


def default_candidates():
    """{label: zero-arg factory -> fresh agent(obs) policy}"""
    candidates = {}

    # A 50-seed / 100-real-game paired validation recorded 600 replans.
    # None selected a single-tile crop, single-quadrant crop, or single-
    # animal candidate. Omitting those 13 dominated candidates keeps the
    # search lean, while still leaving room for a few targeted counter-
    # openers added after replay-backed Kaggle loss review.

    # NW+NE melon scaled with a hired hand -- see Phase 4/5: this beats the
    # single-farmer NW+NE variant by ~$5000/30d, so it's worth having in
    # the candidate pool even though quadrant_MELON alone is already strong.
    for quadrants in (2, 3, 4):
        candidates[f"multi_worker_MELON_{quadrants}q"] = (
            lambda quadrants=quadrants: make_multi_agent(
                "MELON", wait_days=CROP_INFO["MELON"]["max_yield_day"],
                target_quadrants=quadrants,
            )
        )

    # Fast-income counter-openers: public losses showed the herd-heavy pool
    # was missing answers to melon floods and goose/wheat tempo starts.
    for crop in ("WHEAT", "CARROT"):
        candidates[f"multi_worker_{crop}_2q"] = (
            lambda crop=crop: make_multi_agent(
                crop,
                wait_days=CROP_INFO[crop]["max_yield_day"],
                target_quadrants=2,
            )
        )

    # Phase 10: a hired hand tending its OWN animal (no BUY_LAND needed --
    # unlike multi_worker_MELON, animals only need a coop/pasture on
    # already-unlocked land) beat every other candidate outright when
    # measured directly: ~$610-680/day vs multi_worker_MELON's ~$450-480/day.
    # This is exactly the "measurable win-rate improvement" Phase 10's plan
    # asks for, found by trying a genuinely new candidate rather than tuning
    # search parameters on the existing pool.
    for a, b in [("COW", "COW"), ("COW", "SHEEP")]:
        candidates[f"dual_{a}_{b}"] = (
            lambda a=a, b=b: make_dual_animal_agent(a, animal_b=b)
        )
    candidates["dual_GOOSE_GOOSE"] = (
        lambda: make_dual_animal_agent("GOOSE", animal_b="GOOSE")
    )

    # Extra hands are extremely cheap, but only useful when each owns a
    # compact operation. Diversifying products also avoids driving one
    # premium market all the way to its $1 floor.
    candidates["triple_COW_SHEEP_GOOSE"] = (
        lambda: make_dual_animal_agent("COW", animal_b="SHEEP", extra_animals=["GOOSE"])
    )
    candidates["triple_COW_COW_SHEEP"] = (
        lambda: make_dual_animal_agent("COW", animal_b="COW", extra_animals=["SHEEP"])
    )
    candidates["quad_COW_COW_COW_SHEEP"] = (
        lambda: make_dual_animal_agent(
            "COW", animal_b="COW", extra_animals=["COW", "SHEEP"]
        )
    )
    candidates["quad_COW_COW_SHEEP_SHEEP"] = (
        lambda: make_dual_animal_agent(
            "COW", animal_b="COW", extra_animals=["SHEEP", "SHEEP"]
        )
    )

    return candidates
