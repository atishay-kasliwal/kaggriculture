"""Run a persistent, paired local planner ladder on the real Kaggle engine."""
import argparse
import hashlib
import itertools
import json
import math
import sqlite3
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

from kaggle_environments import make

from planner.versions import VERSIONS, make_version


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, started_at TEXT DEFAULT CURRENT_TIMESTAMP,
  seed_count INTEGER NOT NULL, versions_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS games (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL, seed INTEGER NOT NULL,
  player0 TEXT NOT NULL, player1 TEXT NOT NULL, score0 REAL NOT NULL,
  score1 REAL NOT NULL, winner INTEGER, elapsed_ms REAL NOT NULL,
  FOREIGN KEY(run_id) REFERENCES runs(id)
);
CREATE TABLE IF NOT EXISTS player_results (
  game_id INTEGER NOT NULL, player INTEGER NOT NULL, planner TEXT NOT NULL,
  money REAL NOT NULL, animals INTEGER NOT NULL, land_quadrants INTEGER NOT NULL,
  max_workers INTEGER NOT NULL, hires_ordered INTEGER NOT NULL,
  agent_runtime_ms REAL NOT NULL, max_turn_ms REAL NOT NULL,
  PRIMARY KEY(game_id, player), FOREIGN KEY(game_id) REFERENCES games(id)
);
CREATE TABLE IF NOT EXISTS decisions (
  game_id INTEGER NOT NULL, player INTEGER NOT NULL, day INTEGER NOT NULL,
  chosen_strategy TEXT NOT NULL, second_best_candidate TEXT,
  rollout_score_best REAL, rollout_score_second REAL,
  planning_time_ms REAL, market_state_hash TEXT, top3_json TEXT NOT NULL,
  FOREIGN KEY(game_id) REFERENCES games(id)
);
CREATE TABLE IF NOT EXISTS experiments (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, status TEXT NOT NULL,
  parent_id TEXT, planner_version TEXT, hypothesis TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, decided_at TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS run_experiments (
  run_id INTEGER NOT NULL, experiment_id TEXT NOT NULL, planner TEXT NOT NULL,
  PRIMARY KEY(run_id, experiment_id), FOREIGN KEY(run_id) REFERENCES runs(id),
  FOREIGN KEY(experiment_id) REFERENCES experiments(id)
);
"""


class MeasuredAgent:
    def __init__(self, planner):
        self.planner = planner
        self.total_runtime = 0.0
        self.max_runtime = 0.0
        self.max_workers = 1
        self.hires_ordered = 0
        self.decision_telemetry = []

    def __call__(self, obs):
        me = obs["farms"][obs["player"]]
        self.max_workers = max(self.max_workers, 1 + len(me["hands"]))
        history_before = len(self.planner.state["history"])
        market_payload = {
            "inventory": dict(obs["market"]["inventory"]),
            "prices": dict(obs["market"]["prices"]),
            "shops": list(obs["town"]["unlocked_shops"]),
        }
        market_hash = hashlib.sha256(
            json.dumps(market_payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()[:16]
        started = time.perf_counter()
        action = self.planner(obs)
        elapsed = time.perf_counter() - started
        self.total_runtime += elapsed
        self.max_runtime = max(self.max_runtime, elapsed)
        for _ in self.planner.state["history"][history_before:]:
            self.decision_telemetry.append({
                "planning_time_ms": elapsed * 1000,
                "market_state_hash": market_hash,
            })
        self.hires_ordered += sum(
            order == ["HIRE"] for order in action.get("market", [])
        )
        return action

    def kaggle_agent(self):
        # kaggle-environments inspects function arity; passing a callable
        # instance makes it count `self` and incorrectly supply config.
        def agent(obs):
            return self(obs)
        return agent


def count_animals(farm):
    return sum(
        isinstance(tile, dict) and tile.get("animal") is not None
        for row in farm["tiles"] for tile in row
    )


def play_game(seed, names):
    config = {"episodeSteps": 720, "seed": seed}
    planners = [make_version(name, config) for name in names]
    agents = [MeasuredAgent(planner) for planner in planners]
    env = make("kaggriculture", configuration=config, debug=False)
    started = time.perf_counter()
    env.run([agent.kaggle_agent() for agent in agents])
    elapsed = time.perf_counter() - started
    final = env.steps[-1]
    observation = final[0].observation
    farms = observation["farms"]
    scores = [final[i].reward for i in range(2)]
    winner = 0 if scores[0] > scores[1] else (1 if scores[1] > scores[0] else None)
    results = []
    for player in range(2):
        farm = farms[player]
        measured = agents[player]
        results.append({
            "money": scores[player],
            "animals": count_animals(farm),
            "land_quadrants": len(farm["unlocked_quadrants"]),
            "max_workers": measured.max_workers,
            "hires_ordered": measured.hires_ordered,
            "agent_runtime_ms": measured.total_runtime * 1000,
            "max_turn_ms": measured.max_runtime * 1000,
            "decisions": planners[player].state["history"],
            "decision_telemetry": measured.decision_telemetry,
        })
    return scores, winner, elapsed * 1000, results


def save_game(db, run_id, seed, names, scores, winner, elapsed_ms, results):
    cursor = db.execute(
        "INSERT INTO games(run_id,seed,player0,player1,score0,score1,winner,elapsed_ms) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (run_id, seed, names[0], names[1], scores[0], scores[1], winner, elapsed_ms),
    )
    game_id = cursor.lastrowid
    for player, result in enumerate(results):
        db.execute(
            "INSERT INTO player_results VALUES(?,?,?,?,?,?,?,?,?,?)",
            (game_id, player, names[player], result["money"], result["animals"],
             result["land_quadrants"], result["max_workers"], result["hires_ordered"],
             result["agent_runtime_ms"], result["max_turn_ms"]),
        )
        for index, (day, chosen, top3) in enumerate(result["decisions"]):
            telemetry = result["decision_telemetry"][index]
            best_score = top3[0][1] if top3 else None
            second_name = top3[1][0] if len(top3) > 1 else None
            second_score = top3[1][1] if len(top3) > 1 else None
            db.execute(
                "INSERT INTO decisions VALUES(?,?,?,?,?,?,?,?,?,?)",
                (game_id, player, day, chosen, second_name, best_score,
                 second_score, telemetry["planning_time_ms"],
                 telemetry["market_state_hash"], json.dumps(top3)),
            )
    db.commit()


def bradley_terry(db, run_id, versions):
    ratings = {name: 0.0 for name in versions}
    games = db.execute(
        "SELECT player0,player1,score0,score1 FROM games WHERE run_id=?", (run_id,)
    ).fetchall()
    for iteration in range(800):
        learning_rate = 12.0 / math.sqrt(iteration + 1)
        gradients = {name: 0.0 for name in versions}
        for p0, p1, s0, s1 in games:
            outcome = 1.0 if s0 > s1 else (0.0 if s0 < s1 else 0.5)
            expected = 1.0 / (1.0 + 10 ** ((ratings[p1] - ratings[p0]) / 400.0))
            gradients[p0] += outcome - expected
            gradients[p1] -= outcome - expected
        for name in versions:
            ratings[name] += learning_rate * gradients[name]
    floor = min(ratings.values())
    return {name: value - floor + 1000 for name, value in ratings.items()}


def print_dashboard(db, run_id, versions):
    ratings = bradley_terry(db, run_id, versions)
    rows = db.execute(
        "SELECT planner, COUNT(*), AVG(money), AVG(max_turn_ms), AVG(animals), "
        "AVG(land_quadrants), AVG(max_workers) FROM player_results "
        "JOIN games ON games.id=game_id WHERE run_id=? GROUP BY planner",
        (run_id,),
    ).fetchall()
    print("\nLocal ladder")
    print("planner  rating  games  avg_money  max_turn_ms  animals  land  workers")
    for planner, games, money, runtime, animals, land, workers in sorted(
        rows, key=lambda row: ratings[row[0]], reverse=True
    ):
        print(
            f"{planner:7s} {ratings[planner]:7.1f} {games:6d} {money:10.1f} "
            f"{runtime:12.1f} {animals:8.2f} {land:5.2f} {workers:8.2f}"
        )
    decisions = db.execute(
        "SELECT chosen_strategy,COUNT(*) FROM decisions JOIN games ON games.id=game_id "
        "WHERE run_id=? GROUP BY chosen_strategy ORDER BY COUNT(*) DESC",
        (run_id,),
    ).fetchall()
    print(f"Selections: {dict(decisions)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--versions", nargs="+", default=sorted(VERSIONS))
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--start-seed", type=int, default=0)
    parser.add_argument("--db", type=Path, default=Path(".ladder/ladder.sqlite3"))
    args = parser.parse_args()
    unknown = sorted(set(args.versions) - set(VERSIONS))
    if unknown:
        parser.error(f"unknown versions: {unknown}; available: {sorted(VERSIONS)}")
    if len(args.versions) < 2:
        parser.error("the ladder requires at least two planner versions")

    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(args.db)
    db.executescript(SCHEMA)
    # Built-in controls are registered once; future experiments are added
    # with tools/experiment_registry.py and linked to ladder runs here.
    db.execute(
        "INSERT OR IGNORE INTO experiments(id,title,status,planner_version,hypothesis,notes) "
        "VALUES('EXP001','Legacy Planner V1','accepted','v1','Historical control','Frozen baseline')"
    )
    db.execute(
        "INSERT OR IGNORE INTO experiments(id,title,status,parent_id,planner_version,hypothesis,notes) "
        "VALUES('EXP002','Planner V2','accepted','EXP001','v2',"
        "'Expanded labor and staged land outperform V1','Validated 50-0 paired')"
    )
    cursor = db.execute(
        "INSERT INTO runs(seed_count,versions_json) VALUES(?,?)",
        (args.seeds, json.dumps(args.versions)),
    )
    run_id = cursor.lastrowid
    for experiment_id, planner in (("EXP001", "v1"), ("EXP002", "v2")):
        if planner in args.versions:
            db.execute(
                "INSERT OR IGNORE INTO run_experiments VALUES(?,?,?)",
                (run_id, experiment_id, planner),
            )
    db.commit()

    pairings = list(itertools.combinations(args.versions, 2))
    total_games = args.seeds * len(pairings) * 2
    completed = 0
    for seed in range(args.start_seed, args.start_seed + args.seeds):
        for pairing in pairings:
            for names in (pairing, pairing[::-1]):
                scores, winner, elapsed_ms, results = play_game(seed, names)
                save_game(db, run_id, seed, names, scores, winner, elapsed_ms, results)
                completed += 1
                print(f"[{completed}/{total_games}] seed={seed} {names[0]} {scores[0]:.0f} "
                      f"vs {names[1]} {scores[1]:.0f}")
    print_dashboard(db, run_id, args.versions)
    print(f"Database: {args.db.resolve()} (run_id={run_id})")


if __name__ == "__main__":
    main()
