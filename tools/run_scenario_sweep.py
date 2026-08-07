"""Run a broad fixed-strategy scenario sweep and persist rich logs.

This complements the planner-vs-planner ladder:
  - run_local_ladder.py measures live planner versions
  - run_scenario_sweep.py stress-tests a large catalog of fixed openings
    across crops, land expansion, hiring, and animal mixes

The goal is not to pick one permanent hard-coded policy. It is to build an
offline evidence base: which economic shapes win, which lose, how fast they
scale, and where the planner's candidate pool is still too narrow.
"""
import argparse
import csv
import itertools
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

from ladder_core import SCHEMA
from my_agents.animal_loop import ANIMAL_INFO, make_agent as make_animal_agent
from my_agents.dual_worker_animal import make_agent as make_herd_agent
from my_agents.hybrid_crop_animal import make_agent as make_hybrid_agent
from my_agents.multi_worker_crop import QUADRANT_POOLS, make_agent as make_multi_agent
from my_agents.quadrant_crop import make_agent as make_quadrant_agent
from my_agents.single_crop_loop import CROP_INFO, make_agent as make_single_crop_agent


ANIMAL_PRIORITY = {"COW": 0, "SHEEP": 1, "GOOSE": 2}
FAMILY_CHOICES = ("single_tile_crop", "solo_crop", "multi_crop", "animal", "hybrid")


def _json_default(value):
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _json_dumps(value):
    return json.dumps(value, sort_keys=True, default=_json_default)


def _safe_slug(text):
    return re.sub(r"[^a-zA-Z0-9_.-]+", "-", text).strip("-") or "scenario"


def count_animals(farm):
    return sum(
        isinstance(tile, dict) and tile.get("animal") is not None
        for row in farm["tiles"] for tile in row
    )


def _scenario_tiles(quadrants):
    return [tile for pool in QUADRANT_POOLS[:quadrants] for tile in pool]


def _harvest_wait(crop):
    return CROP_INFO[crop]["max_yield_day"]


def build_scenario_catalog(args):
    scenarios = []
    crops = list(args.crops)
    animals = sorted(set(args.animals), key=lambda name: ANIMAL_PRIORITY[name])

    if "single_tile_crop" in args.families:
        for crop in crops:
            scenarios.append({
                "label": f"tile_{crop}",
                "family": "single_tile_crop",
                "description": f"Single-tile {crop} loop at the shed tile",
                "params": {
                    "kind": "single_tile_crop",
                    "crop": crop,
                    "wait_days": _harvest_wait(crop),
                },
            })

    if "solo_crop" in args.families:
        for crop in crops:
            for quadrants in args.solo_quadrants:
                scenarios.append({
                    "label": f"solo_{crop}_{quadrants}q",
                    "family": "solo_crop",
                    "description": f"Single farmer managing {crop} across {quadrants} quadrants",
                    "params": {
                        "kind": "quadrant_crop",
                        "crop": crop,
                        "quadrants": quadrants,
                        "wait_days": _harvest_wait(crop),
                        "buy_land_on_turn0": max(0, quadrants - 1),
                    },
                })

    if "multi_crop" in args.families:
        for crop in crops:
            for quadrants in args.multi_quadrants:
                for reserve in args.operating_reserves:
                    reserve_suffix = f"_r{reserve}" if len(args.operating_reserves) > 1 else ""
                    scenarios.append({
                        "label": f"multi_{crop}_{quadrants}q{reserve_suffix}",
                        "family": "multi_crop",
                        "description": (
                            f"Worker-scaled {crop} across {quadrants} quadrants "
                            f"with operating reserve ${reserve}"
                        ),
                        "params": {
                            "kind": "multi_crop",
                            "crop": crop,
                            "target_quadrants": quadrants,
                            "wait_days": _harvest_wait(crop),
                            "operating_reserve": reserve,
                        },
                    })

    if "animal" in args.families:
        for herd_size in range(1, args.max_herd_size + 1):
            for herd in itertools.combinations_with_replacement(animals, herd_size):
                ordered = tuple(sorted(herd, key=lambda name: ANIMAL_PRIORITY[name]))
                family = "animal_single" if herd_size == 1 else "animal_herd"
                scenarios.append({
                    "label": f"herd_{'_'.join(ordered)}",
                    "family": family,
                    "description": f"{herd_size}-animal composition: {' / '.join(ordered)}",
                    "params": {
                        "kind": "animal_herd",
                        "animals": list(ordered),
                        },
                    })

    if "hybrid" in args.families:
        for crop in crops:
            for quadrants in args.multi_quadrants:
                for reserve in args.operating_reserves:
                    for transition_day in args.transition_days:
                        for farmer_animal in animals:
                            for extra_count in range(args.max_hybrid_extra_animals + 1):
                                for extra_combo in itertools.combinations_with_replacement(animals, extra_count):
                                    ordered_extra = tuple(sorted(extra_combo, key=lambda name: ANIMAL_PRIORITY[name]))
                                    herd_suffix = "_".join((farmer_animal,) + ordered_extra)
                                    reserve_suffix = f"_r{reserve}" if len(args.operating_reserves) > 1 else ""
                                    scenarios.append({
                                        "label": f"hybrid_{crop}_{quadrants}q_d{transition_day}_{herd_suffix}{reserve_suffix}",
                                        "family": "hybrid",
                                        "description": (
                                            f"{crop} expansion across {quadrants} quadrants, "
                                            f"then transition on day {transition_day} into "
                                            f"{' / '.join((farmer_animal,) + ordered_extra)}"
                                        ),
                                        "params": {
                                            "kind": "hybrid_crop_herd",
                                            "crop": crop,
                                            "target_quadrants": quadrants,
                                            "wait_days": _harvest_wait(crop),
                                            "transition_day": transition_day,
                                            "operating_reserve": reserve,
                                            "farmer_animal": farmer_animal,
                                            "extra_animals": list(ordered_extra),
                                        },
                                    })

    scenarios = sorted(scenarios, key=lambda spec: (spec["family"], spec["label"]))
    if args.max_scenarios is not None:
        scenarios = scenarios[:args.max_scenarios]
    return scenarios


def instantiate_scenario(spec):
    params = spec["params"]
    kind = params["kind"]
    track = {}
    if kind == "single_tile_crop":
        return make_single_crop_agent(
            params["crop"],
            track=track,
            wait_days=params["wait_days"],
        )
    if kind == "quadrant_crop":
        return make_quadrant_agent(
            params["crop"],
            track=track,
            wait_days=params["wait_days"],
            tiles=_scenario_tiles(params["quadrants"]),
            buy_land_on_turn0=params["buy_land_on_turn0"],
        )
    if kind == "multi_crop":
        return make_multi_agent(
            params["crop"],
            track=track,
            wait_days=params["wait_days"],
            target_quadrants=params["target_quadrants"],
            operating_reserve=params["operating_reserve"],
        )
    if kind == "animal_herd":
        animals = list(params["animals"])
        if len(animals) == 1:
            return make_animal_agent(animals[0], track=track)
        return make_herd_agent(
            animals[0],
            animal_b=animals[1],
            track=track,
            extra_animals=animals[2:],
        )
    if kind == "hybrid_crop_herd":
        return make_hybrid_agent(
            params["crop"],
            farmer_animal=params["farmer_animal"],
            extra_animals=params["extra_animals"],
            track=track,
            wait_days=params["wait_days"],
            target_quadrants=params["target_quadrants"],
            transition_day=params["transition_day"],
            operating_reserve=params["operating_reserve"],
        )
    raise ValueError(f"Unknown scenario kind {kind!r}")


class MeasuredScenarioAgent:
    def __init__(self, spec):
        self.spec = spec
        self.agent = instantiate_scenario(spec)
        self.total_runtime = 0.0
        self.max_runtime = 0.0
        self.max_workers = 1
        self.hires_ordered = 0

    def __call__(self, obs):
        me = obs["farms"][obs["player"]]
        self.max_workers = max(self.max_workers, 1 + len(me["hands"]))
        started = time.perf_counter()
        action = self.agent(obs)
        elapsed = time.perf_counter() - started
        self.total_runtime += elapsed
        self.max_runtime = max(self.max_runtime, elapsed)
        self.hires_ordered += sum(order == ["HIRE"] for order in action.get("market", []))
        return action

    def kaggle_agent(self):
        def agent(obs):
            return self(obs)
        return agent


def _extract_state_attr(state, key):
    if hasattr(state, key):
        return getattr(state, key)
    if isinstance(state, dict):
        return state.get(key)
    return None


def _collect_metrics(steps, log_steps=False):
    day_snapshots = {}
    step_rows = []
    for step_index, step in enumerate(steps):
        obs = _extract_state_attr(step[0], "observation")
        if obs is None:
            continue
        day = obs["day"]
        hour = obs.get("hour", step_index % 24)
        for player, farm in enumerate(obs["farms"]):
            row = {
                "player": player,
                "day": day,
                "money": farm["money"],
                "animals": count_animals(farm),
                "land_quadrants": len(farm["unlocked_quadrants"]),
                "workers": 1 + len(farm["hands"]),
            }
            day_snapshots[(player, day)] = row
            if log_steps:
                step_rows.append({
                    "player": player,
                    "step_index": step_index,
                    "day": day,
                    "hour": hour,
                    "money": farm["money"],
                    "animals": row["animals"],
                    "land_quadrants": row["land_quadrants"],
                    "workers": row["workers"],
                })
    day_rows = [
        day_snapshots[key]
        for key in sorted(day_snapshots, key=lambda item: (item[0], item[1]))
    ]
    return day_rows, step_rows


def play_game(seed, specs, episode_steps=720, log_steps=False, replay_dir=None):
    from kaggle_environments import make

    config = {"episodeSteps": episode_steps, "seed": seed}
    measured_agents = [MeasuredScenarioAgent(spec) for spec in specs]
    env = make("kaggriculture", configuration=config, debug=False)
    started = time.perf_counter()
    env.run([agent.kaggle_agent() for agent in measured_agents])
    elapsed_ms = (time.perf_counter() - started) * 1000

    final_step = env.steps[-1]
    final_obs = _extract_state_attr(final_step[0], "observation")
    farms = final_obs["farms"]
    scores = [
        _extract_state_attr(final_step[player], "reward")
        for player in range(2)
    ]
    scores = [
        farm["money"] if score is None else score
        for score, farm in zip(scores, farms)
    ]
    winner = 0 if scores[0] > scores[1] else (1 if scores[1] > scores[0] else None)

    day_rows, step_rows = _collect_metrics(env.steps, log_steps=log_steps)
    replay_path = None
    if replay_dir is not None:
        replay_dir.mkdir(parents=True, exist_ok=True)
        replay_path = replay_dir / (
            f"seed-{seed:04d}_{_safe_slug(specs[0]['label'])}_vs_{_safe_slug(specs[1]['label'])}.json"
        )
        with replay_path.open("w") as handle:
            json.dump(env.toJSON(), handle)

    results = []
    for player, measured in enumerate(measured_agents):
        farm = farms[player]
        track = getattr(measured.agent, "track", {})
        results.append({
            "money": scores[player],
            "animals": count_animals(farm),
            "land_quadrants": len(farm["unlocked_quadrants"]),
            "max_workers": measured.max_workers,
            "hires_ordered": measured.hires_ordered,
            "agent_runtime_ms": measured.total_runtime * 1000,
            "max_turn_ms": measured.max_runtime * 1000,
            "money_by_day": track.get("money_by_day", {}),
            "track": track,
        })
    return scores, winner, elapsed_ms, results, day_rows, step_rows, replay_path


def save_sweep(db, args, scenarios, matchup_count):
    config = {
        "seeds": args.seeds,
        "start_seed": args.start_seed,
        "episode_steps": args.episode_steps,
        "families": list(args.families),
        "crops": list(args.crops),
        "animals": list(args.animals),
        "solo_quadrants": list(args.solo_quadrants),
        "multi_quadrants": list(args.multi_quadrants),
        "operating_reserves": list(args.operating_reserves),
        "max_herd_size": args.max_herd_size,
        "transition_days": list(args.transition_days),
        "max_hybrid_extra_animals": args.max_hybrid_extra_animals,
        "log_steps": args.log_steps,
        "save_replays_dir": str(args.save_replays_dir) if args.save_replays_dir else None,
    }
    cursor = db.execute(
        "INSERT INTO scenario_sweeps(seed_count,scenario_count,matchup_count,config_json,notes) "
        "VALUES(?,?,?,?,?)",
        (args.seeds, len(scenarios), matchup_count, _json_dumps(config), args.notes),
    )
    sweep_id = cursor.lastrowid
    scenario_ids = {}
    for spec in scenarios:
        cursor = db.execute(
            "INSERT INTO scenario_specs(sweep_id,label,family,description,params_json) VALUES(?,?,?,?,?)",
            (sweep_id, spec["label"], spec["family"], spec["description"], _json_dumps(spec["params"])),
        )
        scenario_ids[spec["label"]] = cursor.lastrowid
    db.commit()
    return sweep_id, scenario_ids


def save_game(db, sweep_id, seed, specs, scenario_ids, scores, winner, elapsed_ms,
              results, day_rows, step_rows, replay_path):
    cursor = db.execute(
        "INSERT INTO scenario_games(sweep_id,seed,scenario0_id,scenario1_id,score0,score1,winner,elapsed_ms,replay_path) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            sweep_id,
            seed,
            scenario_ids[specs[0]["label"]],
            scenario_ids[specs[1]["label"]],
            scores[0],
            scores[1],
            winner,
            elapsed_ms,
            str(replay_path) if replay_path else None,
        ),
    )
    game_id = cursor.lastrowid
    for player, result in enumerate(results):
        db.execute(
            "INSERT INTO scenario_player_results(game_id,player,scenario_id,money,animals,land_quadrants,"
            "max_workers,hires_ordered,agent_runtime_ms,max_turn_ms,money_by_day_json,track_json) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                game_id,
                player,
                scenario_ids[specs[player]["label"]],
                result["money"],
                result["animals"],
                result["land_quadrants"],
                result["max_workers"],
                result["hires_ordered"],
                result["agent_runtime_ms"],
                result["max_turn_ms"],
                _json_dumps(result["money_by_day"]),
                _json_dumps(result["track"]),
            ),
        )
    for row in day_rows:
        db.execute(
            "INSERT INTO scenario_day_metrics(game_id,player,day,money,animals,land_quadrants,workers) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                game_id,
                row["player"],
                row["day"],
                row["money"],
                row["animals"],
                row["land_quadrants"],
                row["workers"],
            ),
        )
    for row in step_rows:
        db.execute(
            "INSERT INTO scenario_step_metrics(game_id,player,step_index,day,hour,money,animals,land_quadrants,workers) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                game_id,
                row["player"],
                row["step_index"],
                row["day"],
                row["hour"],
                row["money"],
                row["animals"],
                row["land_quadrants"],
                row["workers"],
            ),
        )
    db.commit()


def export_reports(db, sweep_id, scenarios, export_dir):
    export_dir.mkdir(parents=True, exist_ok=True)
    (export_dir / "catalog.json").write_text(json.dumps(scenarios, indent=2, sort_keys=True))

    summary_rows = db.execute(
        """
        SELECT
          s.label,
          s.family,
          COUNT(*) AS games,
          SUM(CASE WHEN g.winner = r.player THEN 1 ELSE 0 END) AS wins,
          SUM(CASE WHEN g.winner IS NULL THEN 1 ELSE 0 END) AS ties,
          SUM(CASE WHEN g.winner IS NOT NULL AND g.winner != r.player THEN 1 ELSE 0 END) AS losses,
          AVG(r.money) AS avg_money,
          AVG(r.animals) AS avg_animals,
          AVG(r.land_quadrants) AS avg_land,
          AVG(r.max_workers) AS avg_workers,
          AVG(r.hires_ordered) AS avg_hires,
          AVG(r.max_turn_ms) AS avg_max_turn_ms
        FROM scenario_player_results r
        JOIN scenario_games g ON g.id = r.game_id
        JOIN scenario_specs s ON s.id = r.scenario_id
        WHERE g.sweep_id = ?
        GROUP BY s.id
        ORDER BY avg_money DESC, wins DESC, label ASC
        """,
        (sweep_id,),
    ).fetchall()

    with (export_dir / "scenario_summary.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "label", "family", "games", "wins", "ties", "losses", "avg_money",
            "avg_animals", "avg_land", "avg_workers", "avg_hires", "avg_max_turn_ms",
        ])
        writer.writerows(summary_rows)

    matchup_rows = db.execute(
        """
        SELECT
          s0.label,
          s1.label,
          COUNT(*) AS games,
          AVG(g.score0) AS avg_score0,
          AVG(g.score1) AS avg_score1,
          SUM(CASE WHEN g.winner = 0 THEN 1 ELSE 0 END) AS wins_as_p0,
          SUM(CASE WHEN g.winner = 1 THEN 1 ELSE 0 END) AS losses_as_p0,
          SUM(CASE WHEN g.winner IS NULL THEN 1 ELSE 0 END) AS ties
        FROM scenario_games g
        JOIN scenario_specs s0 ON s0.id = g.scenario0_id
        JOIN scenario_specs s1 ON s1.id = g.scenario1_id
        WHERE g.sweep_id = ?
        GROUP BY s0.label, s1.label
        ORDER BY games DESC, s0.label, s1.label
        """,
        (sweep_id,),
    ).fetchall()

    with (export_dir / "matchups.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "scenario0", "scenario1", "games", "avg_score0", "avg_score1",
            "wins_as_p0", "losses_as_p0", "ties",
        ])
        writer.writerows(matchup_rows)


def print_summary(db, sweep_id):
    rows = db.execute(
        """
        SELECT
          s.label,
          s.family,
          COUNT(*) AS games,
          SUM(CASE WHEN g.winner = r.player THEN 1 ELSE 0 END) AS wins,
          AVG(r.money) AS avg_money,
          AVG(r.land_quadrants) AS avg_land,
          AVG(r.max_workers) AS avg_workers
        FROM scenario_player_results r
        JOIN scenario_games g ON g.id = r.game_id
        JOIN scenario_specs s ON s.id = r.scenario_id
        WHERE g.sweep_id = ?
        GROUP BY s.id
        ORDER BY avg_money DESC, wins DESC, s.label ASC
        LIMIT 12
        """,
        (sweep_id,),
    ).fetchall()
    print("\nScenario sweep top performers")
    print("label                         family         games  wins  avg_money  land  workers")
    for label, family, games, wins, avg_money, avg_land, avg_workers in rows:
        print(
            f"{label:28s} {family:13s} {games:5d} {wins:5d} "
            f"{avg_money:10.1f} {avg_land:5.2f} {avg_workers:8.2f}"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path(".ladder/ladder.sqlite3"))
    parser.add_argument("--seeds", type=int, default=1)
    parser.add_argument("--start-seed", type=int, default=0)
    parser.add_argument("--episode-steps", type=int, default=720)
    parser.add_argument("--families", nargs="+", choices=FAMILY_CHOICES, default=list(FAMILY_CHOICES))
    parser.add_argument("--crops", nargs="+", choices=sorted(CROP_INFO), default=sorted(CROP_INFO))
    parser.add_argument("--animals", nargs="+", choices=sorted(ANIMAL_INFO), default=sorted(ANIMAL_INFO))
    parser.add_argument("--solo-quadrants", nargs="+", type=int, default=[1, 2, 3, 4])
    parser.add_argument("--multi-quadrants", nargs="+", type=int, default=[1, 2, 3, 4])
    parser.add_argument("--operating-reserves", nargs="+", type=int, default=[800])
    parser.add_argument("--max-herd-size", type=int, default=4)
    parser.add_argument("--transition-days", nargs="+", type=int, default=[8])
    parser.add_argument("--max-hybrid-extra-animals", type=int, default=1)
    parser.add_argument("--max-scenarios", type=int)
    parser.add_argument("--log-steps", action="store_true")
    parser.add_argument("--save-replays-dir", type=Path)
    parser.add_argument("--export-dir", type=Path)
    parser.add_argument("--notes", default="")
    args = parser.parse_args()

    args.solo_quadrants = sorted(set(q for q in args.solo_quadrants if 1 <= q <= 4))
    args.multi_quadrants = sorted(set(q for q in args.multi_quadrants if 1 <= q <= 4))
    args.operating_reserves = sorted(set(r for r in args.operating_reserves if r >= 0))
    args.transition_days = sorted(set(day for day in args.transition_days if day >= 0))
    if not args.solo_quadrants and not args.multi_quadrants and any(
        family in args.families for family in ("solo_crop", "multi_crop")
    ):
        parser.error("at least one quadrant target must be selected for crop scenarios")
    if args.max_herd_size < 1:
        parser.error("--max-herd-size must be at least 1")
    if args.max_hybrid_extra_animals < 0:
        parser.error("--max-hybrid-extra-animals must be at least 0")
    if not args.transition_days and "hybrid" in args.families:
        parser.error("at least one transition day must be selected for hybrid scenarios")
    if args.episode_steps < 1:
        parser.error("--episode-steps must be at least 1")

    scenarios = build_scenario_catalog(args)
    if len(scenarios) < 2:
        parser.error("scenario sweep requires at least two scenarios")

    pairings = list(itertools.combinations(scenarios, 2))
    matchup_count = args.seeds * len(pairings) * 2

    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(args.db)
    db.executescript(SCHEMA)
    sweep_id, scenario_ids = save_sweep(db, args, scenarios, matchup_count)

    export_dir = args.export_dir or Path(f".ladder/scenario-sweeps/run-{sweep_id}")
    replay_dir = None
    if args.save_replays_dir is not None:
        replay_dir = args.save_replays_dir / f"run-{sweep_id}"

    completed = 0
    total_games = matchup_count
    for seed in range(args.start_seed, args.start_seed + args.seeds):
        for spec0, spec1 in pairings:
            for ordered_specs in ((spec0, spec1), (spec1, spec0)):
                scores, winner, elapsed_ms, results, day_rows, step_rows, replay_path = play_game(
                    seed,
                    ordered_specs,
                    episode_steps=args.episode_steps,
                    log_steps=args.log_steps,
                    replay_dir=replay_dir,
                )
                save_game(
                    db,
                    sweep_id,
                    seed,
                    ordered_specs,
                    scenario_ids,
                    scores,
                    winner,
                    elapsed_ms,
                    results,
                    day_rows,
                    step_rows,
                    replay_path,
                )
                completed += 1
                print(
                    f"[{completed}/{total_games}] seed={seed} "
                    f"{ordered_specs[0]['label']} {scores[0]:.0f} vs "
                    f"{ordered_specs[1]['label']} {scores[1]:.0f}"
                )

    db.execute(
        "UPDATE scenario_sweeps SET completed_at=CURRENT_TIMESTAMP WHERE id=?",
        (sweep_id,),
    )
    db.commit()

    export_reports(db, sweep_id, scenarios, export_dir)
    print_summary(db, sweep_id)
    print(f"\nSweep id: {sweep_id}")
    print(f"Database: {args.db.resolve()}")
    print(f"Exports:  {export_dir.resolve()}")
    if replay_dir is not None:
        print(f"Replays:  {replay_dir.resolve()}")


if __name__ == "__main__":
    main()
