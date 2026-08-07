"""Export a lightweight live JSON status snapshot for the latest scenario sweep."""
import argparse
import json
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ladder_core import SCHEMA


def _parse_timestamp(value):
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def _isoformat(value):
    if value is None:
        return None
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _write_json_atomic(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", delete=False, dir=path.parent) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        tmp_name = handle.name
    Path(tmp_name).replace(path)


def _fetch_status(db, sweep_id=None):
    sweep = db.execute(
        """
        SELECT id, started_at, completed_at, seed_count, scenario_count, matchup_count, config_json, notes
        FROM scenario_sweeps
        WHERE id = COALESCE(?, (SELECT id FROM scenario_sweeps ORDER BY id DESC LIMIT 1))
        """,
        (sweep_id,),
    ).fetchone()
    if sweep is None:
        return {
            "generatedAt": _isoformat(datetime.now(timezone.utc)),
            "available": False,
            "message": "No scenario sweeps found.",
        }

    sweep_id, started_at, completed_at, seed_count, scenario_count, matchup_count, config_json, notes = sweep
    completed_games, avg_elapsed_ms = db.execute(
        """
        SELECT COUNT(*), AVG(elapsed_ms)
        FROM scenario_games
        WHERE sweep_id = ?
        """,
        (sweep_id,),
    ).fetchone()
    completed_games = completed_games or 0
    avg_elapsed_ms = float(avg_elapsed_ms or 0.0)
    remaining_games = max(0, matchup_count - completed_games)
    progress = (completed_games / matchup_count) if matchup_count else 0.0

    started_dt = _parse_timestamp(started_at)
    completed_dt = _parse_timestamp(completed_at)
    now = datetime.now(timezone.utc)
    elapsed_wall_seconds = (now - started_dt).total_seconds() if started_dt else None
    eta_seconds = (remaining_games * avg_elapsed_ms / 1000.0) if avg_elapsed_ms > 0 and remaining_games > 0 else 0.0
    estimated_finish = completed_dt or (now + timedelta(seconds=eta_seconds) if remaining_games > 0 and avg_elapsed_ms > 0 else None)

    top_rows = db.execute(
        """
        SELECT
          s.label,
          s.family,
          COUNT(*) AS games,
          SUM(CASE WHEN g.winner = r.player THEN 1 ELSE 0 END) AS wins,
          SUM(CASE WHEN g.winner IS NULL THEN 1 ELSE 0 END) AS ties,
          SUM(CASE WHEN g.winner IS NOT NULL AND g.winner != r.player THEN 1 ELSE 0 END) AS losses,
          AVG(r.money) AS avg_money,
          AVG(r.land_quadrants) AS avg_land,
          AVG(r.max_workers) AS avg_workers
        FROM scenario_player_results r
        JOIN scenario_games g ON g.id = r.game_id
        JOIN scenario_specs s ON s.id = r.scenario_id
        WHERE g.sweep_id = ?
        GROUP BY s.id
        ORDER BY avg_money DESC, wins DESC, s.label ASC
        LIMIT 8
        """,
        (sweep_id,),
    ).fetchall()
    top_scenarios = [
        {
            "label": row[0],
            "family": row[1],
            "games": row[2],
            "wins": row[3],
            "ties": row[4],
            "losses": row[5],
            "avgMoney": row[6],
            "avgLand": row[7],
            "avgWorkers": row[8],
        }
        for row in top_rows
    ]

    recent_rows = db.execute(
        """
        SELECT
          g.id,
          g.seed,
          s0.label,
          s1.label,
          g.score0,
          g.score1,
          g.winner,
          g.elapsed_ms
        FROM scenario_games g
        JOIN scenario_specs s0 ON s0.id = g.scenario0_id
        JOIN scenario_specs s1 ON s1.id = g.scenario1_id
        WHERE g.sweep_id = ?
        ORDER BY g.id DESC
        LIMIT 10
        """,
        (sweep_id,),
    ).fetchall()
    recent_games = [
        {
            "gameId": row[0],
            "seed": row[1],
            "scenario0": row[2],
            "scenario1": row[3],
            "score0": row[4],
            "score1": row[5],
            "winner": row[6],
            "elapsedMs": row[7],
        }
        for row in recent_rows
    ]

    return {
        "generatedAt": _isoformat(now),
        "available": True,
        "sweepId": sweep_id,
        "status": "completed" if completed_dt or completed_games >= matchup_count else "running",
        "startedAt": _isoformat(started_dt),
        "completedAt": _isoformat(completed_dt),
        "estimatedFinishAt": _isoformat(estimated_finish),
        "seedCount": seed_count,
        "scenarioCount": scenario_count,
        "matchupCount": matchup_count,
        "completedGames": completed_games,
        "remainingGames": remaining_games,
        "progress": progress,
        "avgElapsedMs": avg_elapsed_ms,
        "elapsedWallSeconds": elapsed_wall_seconds,
        "etaSeconds": eta_seconds,
        "notes": notes,
        "config": json.loads(config_json) if config_json else {},
        "topScenarios": top_scenarios,
        "recentGames": recent_games,
    }


def export_status(db_path, outputs, sweep_id=None):
    db = sqlite3.connect(db_path)
    db.executescript(SCHEMA)
    payload = _fetch_status(db, sweep_id=sweep_id)
    db.close()
    for output in outputs:
        _write_json_atomic(output, payload)
    return payload


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path, action="append", required=True)
    parser.add_argument("--sweep-id", type=int)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--interval", type=float, default=5.0)
    args = parser.parse_args()

    while True:
        export_status(args.db, args.output, sweep_id=args.sweep_id)
        if not args.watch:
            break
        time.sleep(max(1.0, args.interval))


if __name__ == "__main__":
    main()
