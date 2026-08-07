"""Generate mutations, test them against the champion, and auto-promote."""
import argparse
from collections import Counter
import json
import math
import sqlite3
import statistics
import sys
from pathlib import Path

sys.path.insert(0, ".")

from kaggle_environments import make

from ladder_core import SCHEMA
from planner.executor import make_planner_agent
from planner.versions import v2_candidates
from research.genomes import StrategyGenome, generate_mutations, seed_genomes


DISCOVERY_SCHEMA = """
CREATE TABLE IF NOT EXISTS strategy_genomes (
  id TEXT PRIMARY KEY, genome_json TEXT NOT NULL, parent_id TEXT,
  mutation TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS champions (
  id INTEGER PRIMARY KEY, parent_id INTEGER, base_version TEXT NOT NULL,
  genomes_json TEXT NOT NULL, promoted_genome_id TEXT,
  source_experiment TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS promotion_trials (
  id INTEGER PRIMARY KEY, champion_id INTEGER NOT NULL, experiment_id TEXT NOT NULL,
  genome_id TEXT NOT NULL, seed_count INTEGER NOT NULL, wins INTEGER NOT NULL,
  ties INTEGER NOT NULL, losses INTEGER NOT NULL, mean_delta REAL NOT NULL,
  standard_error REAL, lower_confidence_bound REAL, promoted INTEGER NOT NULL DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS trial_games (
  trial_id INTEGER NOT NULL, seed INTEGER NOT NULL, challenger_player INTEGER NOT NULL,
  champion_score REAL NOT NULL, challenger_score REAL NOT NULL, delta REAL NOT NULL,
  champion_selections_json TEXT NOT NULL, challenger_selections_json TEXT NOT NULL,
  campaign_id INTEGER, completed_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS discovery_campaigns (
  id INTEGER PRIMARY KEY, champion_id INTEGER NOT NULL, challenger_count INTEGER NOT NULL,
  seeds_per_challenger INTEGER NOT NULL, total_games INTEGER NOT NULL,
  completed_games INTEGER NOT NULL DEFAULT 0, completed_challengers INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'running', current_challenger INTEGER,
  current_genome_id TEXT, current_seed INTEGER, current_side INTEGER,
  started_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  completed_at TEXT
);
CREATE TABLE IF NOT EXISTS discovery_events (
  id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL,
  occurred_at TEXT DEFAULT CURRENT_TIMESTAMP, event_type TEXT NOT NULL,
  challenger_number INTEGER, genome_id TEXT, seed INTEGER, player_side INTEGER,
  outcome TEXT, message TEXT NOT NULL
);
"""


CORE_GENOME = StrategyGenome("herd", animals=("COW", "COW", "COW", "SHEEP"))


def ensure_champion(db):
    db.executescript(SCHEMA)
    db.executescript(DISCOVERY_SCHEMA)
    ensure_column(db, "promotion_trials", "campaign_id", "INTEGER")
    ensure_column(db, "trial_games", "campaign_id", "INTEGER")
    ensure_column(db, "trial_games", "completed_at", "TEXT")
    db.execute(
        "INSERT OR IGNORE INTO experiments(id,title,status,planner_version,hypothesis,notes) "
        "VALUES('EXP002','Planner V2','accepted','v2','Validated champion','Frozen base')"
    )
    row = db.execute("SELECT * FROM champions ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        db.execute(
            "INSERT INTO champions(parent_id,base_version,genomes_json,promoted_genome_id,source_experiment) "
            "VALUES(NULL,'v2','[]',NULL,'EXP002')"
        )
        db.commit()
        row = db.execute("SELECT * FROM champions ORDER BY id DESC LIMIT 1").fetchone()
    return row


def ensure_column(db, table, column, declaration):
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")


def log_event(db, campaign_id, event_type, message, challenger_number=None,
              genome_id=None, seed=None, player_side=None, outcome=None):
    db.execute(
        "INSERT INTO discovery_events(campaign_id,event_type,challenger_number,genome_id,seed,player_side,outcome,message) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (campaign_id, event_type, challenger_number, genome_id, seed,
         player_side, outcome, message),
    )


def refresh_dashboard(db_path, dashboard_path, campaign_id):
    try:
        from ladder_dashboard import generate_dashboard
        generate_dashboard(db_path, dashboard_path)
    except (SystemExit, sqlite3.Error) as exc:
        print(f"[dashboard] update deferred: {exc}")


def load_genome(db, genome_id):
    row = db.execute(
        "SELECT genome_json FROM strategy_genomes WHERE id=?", (genome_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"missing genome {genome_id}")
    return StrategyGenome.from_json(row[0])


def planner_for(config, genomes):
    candidates = v2_candidates()
    for genome in genomes:
        candidates[f"{genome.label}_{genome.id[-6:]}"] = genome.compile()
    return make_planner_agent(config, candidates=candidates)


def selection_counts(planner):
    return Counter(label for _day, label, _top3 in planner.state["history"])


def play(seed, champion_genomes, challenger_genome, challenger_player):
    config = {"episodeSteps": 720, "seed": seed}
    champion = planner_for(config, champion_genomes)
    challenger = planner_for(config, champion_genomes + [challenger_genome])
    agents = [champion, challenger] if challenger_player == 1 else [challenger, champion]
    env = make("kaggriculture", configuration=config, debug=False)
    env.run(agents)
    final = env.steps[-1]
    scores = [final[0].reward, final[1].reward]
    if any(score is None for score in scores):
        raise RuntimeError(f"agent failure on seed={seed}: {[final[i].status for i in range(2)]}")
    challenger_score = scores[challenger_player]
    champion_score = scores[1 - challenger_player]
    return {
        "champion_score": champion_score,
        "challenger_score": challenger_score,
        "delta": challenger_score - champion_score,
        "champion_selections": selection_counts(champion),
        "challenger_selections": selection_counts(challenger),
    }


def summarize(paired_deltas, critical_value):
    mean = statistics.mean(paired_deltas)
    if len(paired_deltas) < 2:
        return mean, None, None
    standard_error = statistics.stdev(paired_deltas) / math.sqrt(len(paired_deltas))
    lower_bound = mean - critical_value * standard_error
    return mean, standard_error, lower_bound


def register_genome(db, parent, child, mutation, champion_experiment):
    db.execute(
        "INSERT OR IGNORE INTO strategy_genomes(id,genome_json,parent_id,mutation) "
        "VALUES(?,?,NULL,'seed_or_champion')",
        (parent.id, parent.to_json()),
    )
    db.execute(
        "INSERT OR IGNORE INTO strategy_genomes(id,genome_json,parent_id,mutation) VALUES(?,?,?,?)",
        (child.id, child.to_json(), parent.id, mutation),
    )
    experiment_id = "EXP_" + child.id.removeprefix("GEN_")
    db.execute(
        "INSERT OR IGNORE INTO experiments(id,title,status,parent_id,planner_version,hypothesis,notes) "
        "VALUES(?,?, 'testing', ?, NULL, ?, ?)",
        (experiment_id, child.label, champion_experiment,
         f"One-locus mutation {mutation} improves the current champion", child.to_json()),
    )
    return experiment_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--challengers", type=int, default=10)
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--start-seed", type=int, default=10000)
    parser.add_argument("--mutation-seed", type=int, default=0)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--min-delta", type=float, default=0.0)
    parser.add_argument("--promote", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--db", type=Path, default=Path(".ladder/ladder.sqlite3"))
    parser.add_argument("--dashboard", type=Path, default=Path(".ladder/dashboard.html"))
    args = parser.parse_args()
    if args.challengers < 1 or args.seeds < 1:
        parser.error("challengers and seeds must be positive")

    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(args.db)
    champion = ensure_champion(db)
    champion_id, _parent, _base, genomes_json, _promoted, champion_experiment, _created = champion
    champion_genome_ids = json.loads(genomes_json)
    champion_genomes = [load_genome(db, genome_id) for genome_id in champion_genome_ids]
    # The frozen V2 candidate population is the champion, not only its most
    # popular herd. Mutating all parameterized V2 seeds preserves diversity
    # and provides a large one-step neighborhood for overnight discovery.
    parents = seed_genomes() + champion_genomes
    mutations = generate_mutations(parents, args.challengers, args.mutation_seed)
    total_games = args.challengers * args.seeds * 2
    cursor = db.execute(
        "INSERT INTO discovery_campaigns(champion_id,challenger_count,seeds_per_challenger,total_games) "
        "VALUES(?,?,?,?)",
        (champion_id, args.challengers, args.seeds, total_games),
    )
    campaign_id = cursor.lastrowid
    log_event(
        db, campaign_id, "campaign_started",
        f"Started {args.challengers} challengers × {args.seeds} paired seeds ({total_games} games).",
    )
    db.commit()
    refresh_dashboard(args.db, args.dashboard, campaign_id)

    # Bonferroni-correct the one-sided promotion threshold because we test
    # several challengers and select the best. Normal approximation is
    # deliberately conservative for overnight runs with >=20 paired seeds.
    critical = statistics.NormalDist().inv_cdf(1 - args.alpha / args.challengers)
    promotable = []
    for number, (parent, child, mutation) in enumerate(mutations, start=1):
        experiment_id = register_genome(db, parent, child, mutation, champion_experiment)
        db.execute(
            "UPDATE discovery_campaigns SET current_challenger=?,current_genome_id=?,"
            "current_seed=?,current_side=NULL,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (number, child.id, args.start_seed, campaign_id),
        )
        log_event(
            db, campaign_id, "challenger_started",
            f"Challenger {number}/{args.challengers} started: {child.label} ({mutation}).",
            number, child.id,
        )
        cursor = db.execute(
            "INSERT INTO promotion_trials(champion_id,experiment_id,genome_id,seed_count,wins,ties,losses,"
            "mean_delta,standard_error,lower_confidence_bound,campaign_id) VALUES(?,?,?,?,0,0,0,0,NULL,NULL,?)",
            (champion_id, experiment_id, child.id, args.seeds, campaign_id),
        )
        trial_id = cursor.lastrowid
        db.commit()
        refresh_dashboard(args.db, args.dashboard, campaign_id)
        paired_deltas = []
        for seed in range(args.start_seed, args.start_seed + args.seeds):
            side_results = []
            for challenger_player in (0, 1):
                db.execute(
                    "UPDATE discovery_campaigns SET current_seed=?,current_side=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (seed, challenger_player, campaign_id),
                )
                log_event(
                    db, campaign_id, "game_started",
                    f"Playing challenger {number}/{args.challengers}, seed {seed}, "
                    f"challenger as player {challenger_player + 1}.",
                    number, child.id, seed, challenger_player,
                )
                db.commit()
                result = play(seed, champion_genomes, child, challenger_player)
                side_results.append(result)
                outcome = "win" if result["delta"] > 0 else ("loss" if result["delta"] < 0 else "tie")
                db.execute(
                    "INSERT INTO trial_games(trial_id,seed,challenger_player,champion_score,challenger_score,delta,"
                    "champion_selections_json,challenger_selections_json,campaign_id,completed_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                    (trial_id, seed, challenger_player, result["champion_score"],
                     result["challenger_score"], result["delta"],
                     json.dumps(result["champion_selections"]),
                     json.dumps(result["challenger_selections"]), campaign_id),
                )
                db.execute(
                    "UPDATE discovery_campaigns SET completed_games=completed_games+1,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (campaign_id,),
                )
                log_event(
                    db, campaign_id, "game_completed",
                    f"Game complete: challenger {outcome}; challenger ${result['challenger_score']:,.0f} "
                    f"vs champion ${result['champion_score']:,.0f} (delta {result['delta']:+,.0f}).",
                    number, child.id, seed, challenger_player, outcome,
                )
                db.commit()
                refresh_dashboard(args.db, args.dashboard, campaign_id)
            paired_deltas.append(statistics.mean(result["delta"] for result in side_results))
        wins = sum(delta > 0 for delta in paired_deltas)
        ties = sum(delta == 0 for delta in paired_deltas)
        losses = len(paired_deltas) - wins - ties
        mean, standard_error, lower_bound = summarize(paired_deltas, critical)
        db.execute(
            "UPDATE promotion_trials SET wins=?,ties=?,losses=?,mean_delta=?,standard_error=?,"
            "lower_confidence_bound=? WHERE id=?",
            (wins, ties, losses, mean, standard_error, lower_bound, trial_id),
        )
        significant = lower_bound is not None and lower_bound > args.min_delta
        status = "candidate" if significant else ("inconclusive" if lower_bound is None else "rejected")
        db.execute(
            "UPDATE experiments SET status=?,decided_at=CURRENT_TIMESTAMP,notes=? WHERE id=?",
            ("testing" if significant else status,
             f"{wins}W/{ties}T/{losses}L mean_delta={mean:.1f} lower_bound={lower_bound}",
             experiment_id),
        )
        db.execute(
            "UPDATE discovery_campaigns SET completed_challengers=completed_challengers+1,"
            "updated_at=CURRENT_TIMESTAMP WHERE id=?", (campaign_id,),
        )
        log_event(
            db, campaign_id, "challenger_completed",
            f"Challenger {number}/{args.challengers} finished {wins}W/{ties}T/{losses}L; "
            f"mean delta {mean:+,.1f}; decision: {status}.",
            number, child.id, outcome=status,
        )
        db.commit()
        refresh_dashboard(args.db, args.dashboard, campaign_id)
        if significant:
            promotable.append((lower_bound, mean, trial_id, experiment_id, child))
        bound_text = "n/a" if lower_bound is None else f"{lower_bound:.1f}"
        print(f"[{number}/{args.challengers}] {child.label} {wins}W/{ties}T/{losses}L "
              f"mean={mean:.1f} lower={bound_text} {status}")

    if args.promote and promotable:
        lower, mean, trial_id, experiment_id, winner = max(
            promotable, key=lambda item: (item[0], item[1])
        )
        new_genomes = champion_genome_ids + [winner.id]
        cursor = db.execute(
            "INSERT INTO champions(parent_id,base_version,genomes_json,promoted_genome_id,source_experiment) "
            "VALUES(?,'v2',?,?,?)",
            (champion_id, json.dumps(new_genomes), winner.id, experiment_id),
        )
        db.execute("UPDATE promotion_trials SET promoted=1 WHERE id=?", (trial_id,))
        db.execute(
            "UPDATE experiments SET status='accepted',decided_at=CURRENT_TIMESTAMP WHERE id=?",
            (experiment_id,),
        )
        db.commit()
        print(f"PROMOTED champion {cursor.lastrowid}: {winner.label} "
              f"mean={mean:.1f} corrected_lower_bound={lower:.1f}")
    else:
        print("No challenger promoted.")
    db.execute(
        "UPDATE discovery_campaigns SET status='completed',current_seed=NULL,current_side=NULL,"
        "completed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?", (campaign_id,),
    )
    log_event(db, campaign_id, "campaign_completed", "Discovery campaign completed.")
    db.commit()
    refresh_dashboard(args.db, args.dashboard, campaign_id)
    print(f"Dashboard: {args.dashboard.resolve()}")
    print(f"Database: {args.db.resolve()}")


if __name__ == "__main__":
    main()
