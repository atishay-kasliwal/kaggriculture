"""Candidate strategies planner/search.py chooses between. Each entry is a
zero-arg factory returning a FRESH policy agent -- never a shared instance,
so scoring a candidate inside a simulated rollout can't leak state (e.g. a
`track` dict) into a later real-game invocation of the same strategy.
"""
from my_agents.multi_worker_crop import make_agent as make_multi_agent
from my_agents.dual_worker_animal import make_agent as make_dual_animal_agent
from my_agents.hybrid_crop_animal import make_agent as make_hybrid_agent
from my_agents.single_crop_loop import CROP_INFO


def default_candidates():
    """{label: zero-arg factory -> fresh agent(obs) policy}"""
    candidates = {}

    # A 50-seed / 100-real-game paired validation recorded 600 replans.
    # None selected a single-tile crop, single-quadrant crop, or single-
    # animal candidate. Omitting those 13 dominated candidates keeps the
    # search lean, while still leaving room for a few targeted counter-
    # openers added after replay-backed Kaggle loss review.

    # MELON remains the strongest crop base. Keep the legacy 4q branch too:
    # the broad sweep only covered up to 3q worker-scaled crops, while local
    # planner validation still needs the old champion's full option set.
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
    # Sweep-backed transitions: MELON -> COW was the strongest hybrid family,
    # especially on 2q with day 6/8 transitions. Carry both timings so the
    # planner can adapt to cash state instead of hard-coding one switch day.
    for transition_day in (6, 8):
        candidates[f"hybrid_MELON_2q_COW_d{transition_day}"] = (
            lambda transition_day=transition_day: make_hybrid_agent(
                "MELON",
                farmer_animal="COW",
                wait_days=CROP_INFO["MELON"]["max_yield_day"],
                target_quadrants=2,
                transition_day=transition_day,
            )
        )
        candidates[f"hybrid_MELON_2q_SHEEP_d{transition_day}"] = (
            lambda transition_day=transition_day: make_hybrid_agent(
                "MELON",
                farmer_animal="SHEEP",
                wait_days=CROP_INFO["MELON"]["max_yield_day"],
                target_quadrants=2,
                transition_day=transition_day,
            )
        )
    candidates["hybrid_MELON_3q_COW_d6"] = (
        lambda: make_hybrid_agent(
            "MELON",
            farmer_animal="COW",
            wait_days=CROP_INFO["MELON"]["max_yield_day"],
            target_quadrants=3,
            transition_day=6,
            operating_reserve=1200,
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

    # Broad sweep result: cow-heavy three-animal herds dominated the measured
    # fixed-policy catalog. Keep the legacy quad herds as well because the
    # quick v2/v3 validation showed they are still part of the live champion.
    candidates["triple_COW_COW_COW"] = (
        lambda: make_dual_animal_agent("COW", animal_b="COW", extra_animals=["COW"])
    )
    candidates["triple_COW_SHEEP_GOOSE"] = (
        lambda: make_dual_animal_agent("COW", animal_b="SHEEP", extra_animals=["GOOSE"])
    )
    candidates["triple_COW_COW_SHEEP"] = (
        lambda: make_dual_animal_agent("COW", animal_b="COW", extra_animals=["SHEEP"])
    )
    candidates["triple_COW_SHEEP_SHEEP"] = (
        lambda: make_dual_animal_agent("COW", animal_b="SHEEP", extra_animals=["SHEEP"])
    )
    candidates["triple_SHEEP_SHEEP_SHEEP"] = (
        lambda: make_dual_animal_agent("SHEEP", animal_b="SHEEP", extra_animals=["SHEEP"])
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
