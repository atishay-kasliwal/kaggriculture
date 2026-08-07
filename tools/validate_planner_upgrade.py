"""Broad real-engine validation for planner candidate-pool changes.

Runs the current planner head-to-head against the pre-expansion candidate
pool, swapping player sides for every seed. Reports paired score statistics
and candidate selections across every periodic replan.
"""
import argparse
import statistics
import sys
from collections import Counter

sys.path.insert(0, ".")

from kaggle_environments import make

from my_agents.multi_worker_crop import make_agent as make_multi_agent
from my_agents.single_crop_loop import CROP_INFO, make_agent as make_crop_agent
from my_agents.quadrant_crop import make_agent as make_quadrant_agent, QUADRANT_TILES
from my_agents.animal_loop import make_agent as make_animal_agent, ANIMAL_INFO
from planner.candidates import default_candidates
from planner.executor import make_planner_agent


def previous_candidates():
    """Candidate pool immediately before land/labor expansion."""
    candidates = {}
    for crop, info in CROP_INFO.items():
        wait = info["max_yield_day"]
        candidates[f"single_{crop}"] = lambda crop=crop, wait=wait: make_crop_agent(
            crop, wait_days=wait
        )
        candidates[f"quadrant_{crop}"] = lambda crop=crop, wait=wait: make_quadrant_agent(
            crop, wait_days=wait, tiles=QUADRANT_TILES
        )
    for animal in ANIMAL_INFO:
        candidates[f"animal_{animal}"] = lambda animal=animal: make_animal_agent(animal)
    for label, factory in default_candidates().items():
        if label.startswith("dual_"):
            candidates[label] = factory
    candidates["multi_worker_MELON"] = lambda: make_multi_agent(
        "MELON", wait_days=CROP_INFO["MELON"]["max_yield_day"],
        target_quadrants=2,
    )
    return candidates


def percentile(values, fraction):
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * fraction)]


def selected_labels(planner):
    return [label for _day, label, _ranked in planner.state["history"]]


def run_match(seed, new_player):
    config = {"episodeSteps": 720, "seed": seed}
    new_planner = make_planner_agent(config)
    old_planner = make_planner_agent(config, candidates=previous_candidates())
    agents = [new_planner, old_planner] if new_player == 0 else [old_planner, new_planner]
    env = make("kaggriculture", configuration=config, debug=False)
    env.run(agents)
    rewards = [state.reward for state in env.steps[-1]]
    new_score = rewards[new_player]
    old_score = rewards[1 - new_player]
    return new_score, old_score, selected_labels(new_planner), selected_labels(old_planner)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--start-seed", type=int, default=0)
    args = parser.parse_args()

    deltas = []
    new_scores = []
    old_scores = []
    new_selections = Counter()
    old_selections = Counter()

    for seed in range(args.start_seed, args.start_seed + args.seeds):
        paired_delta = 0
        for new_player in (0, 1):
            new_score, old_score, new_labels, old_labels = run_match(seed, new_player)
            new_scores.append(new_score)
            old_scores.append(old_score)
            paired_delta += new_score - old_score
            new_selections.update(new_labels)
            old_selections.update(old_labels)
        deltas.append(paired_delta / 2)

    wins = sum(delta > 0 for delta in deltas)
    ties = sum(delta == 0 for delta in deltas)
    losses = len(deltas) - wins - ties
    print(f"Seeds: {len(deltas)} ({len(new_scores)} games; both player sides)")
    print(f"Paired record: {wins}W/{ties}T/{losses}L")
    print(
        "Paired score delta: "
        f"mean={statistics.mean(deltas):.1f} "
        f"median={statistics.median(deltas):.1f} "
        f"p10={percentile(deltas, 0.10):.1f} "
        f"p90={percentile(deltas, 0.90):.1f}"
    )
    print(
        f"Mean scores: new={statistics.mean(new_scores):.1f} "
        f"previous={statistics.mean(old_scores):.1f}"
    )
    print(f"New selections: {dict(new_selections.most_common())}")
    print(f"Previous selections: {dict(old_selections.most_common())}")


if __name__ == "__main__":
    main()
