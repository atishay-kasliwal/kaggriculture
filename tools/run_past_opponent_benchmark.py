"""Benchmark the current candidate against archetypes from past Kaggle opponents.

This is deliberately different from the broad scenario sweep: the input cases
come from replay-backed Kaggle findings, so the benchmark stays anchored to
opponents that actually appeared in our match history.
"""
import argparse
import csv
import importlib.util
import inspect
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from kaggle_environments import make  # noqa: E402
from export_react_dashboard_snapshot import export_snapshot  # noqa: E402
from ladder_core import SCHEMA  # noqa: E402
from my_agents.barathan_melon_wheat import make_agent as make_barathan_agent  # noqa: E402
from my_agents.dual_worker_animal import make_agent as make_herd_agent  # noqa: E402
from my_agents.hybrid_crop_animal import make_agent as make_hybrid_agent  # noqa: E402
from my_agents.multi_worker_crop import make_agent as make_multi_agent  # noqa: E402
from my_agents.single_crop_loop import CROP_INFO  # noqa: E402
from planner.versions import VERSIONS, make_version  # noqa: E402


DEFAULT_DB = Path(".ladder/ladder.sqlite3")
DEFAULT_CANDIDATE = "submission.py"
DEFAULT_REACT_SNAPSHOT = Path("dashboard-react/src/generated/dashboardSnapshot.json")
EPISODE_STEPS = 720
BASE_SEED = 20260807


def _melon_rush_factory(_config):
    return make_multi_agent(
        "MELON",
        wait_days=CROP_INFO["MELON"]["max_yield_day"],
        target_quadrants=2,
    )


def _goose_crop_factory(_config):
    return make_hybrid_agent(
        "WHEAT",
        farmer_animal="GOOSE",
        wait_days=CROP_INFO["WHEAT"]["max_yield_day"],
        target_quadrants=2,
        transition_day=0,
        operating_reserve=800,
    )


def _pasture_livestock_factory(_config):
    return make_herd_agent("COW", animal_b="SHEEP")


def _barathan_melon_wheat_factory(_config):
    return make_barathan_agent()


OPPONENT_ARCHETYPES = {
    "melon rush": {
        "label": "past_melon_rush_2q",
        "description": "Two-quadrant melon expansion, matching the replay-backed melon rush threat.",
        "factory": _melon_rush_factory,
    },
    "goose + crop opener": {
        "label": "past_goose_crop_wheat_2q",
        "description": "Goose farmer plus wheat worker, approximating the fast goose/crop tempo loss.",
        "factory": _goose_crop_factory,
    },
    "pasture livestock opener": {
        "label": "past_cow_sheep_herd",
        "description": "Cow/sheep herd opener for replay labels that identify early pasture pressure.",
        "factory": _pasture_livestock_factory,
    },
    "multi-worker pasture opener": {
        "label": "past_cow_sheep_herd",
        "description": "Cow/sheep herd opener for replay labels that identify early pasture pressure.",
        "factory": _pasture_livestock_factory,
    },
}


TEAM_ARCHETYPE_OVERRIDES = {
    # Replay-backed loss: bugmaker punished us with a melon-rush economy.
    # Keep this named profile so future benchmark tables preserve the exact
    # opponent lesson, while the live planner still uses the shared melon
    # candidate instead of scoring duplicate aliases every replan.
    "bugmaker": {
        "label": "bugmaker_melon_rush_2q",
        "description": "Bugmaker replay profile: two-quadrant melon rush pressure.",
        "factory": _melon_rush_factory,
    },
    "bugman": {
        "label": "bugmaker_melon_rush_2q",
        "description": "Bugmaker replay profile: two-quadrant melon rush pressure.",
        "factory": _melon_rush_factory,
    },
    "barathan aslan": {
        "label": "barathan_melon_wheat",
        "description": "Barathan replay profile: 25-melon opener, day-10 land buy, all-map wheat flood.",
        "factory": _barathan_melon_wheat_factory,
    },
}


def _style_key(style):
    return " ".join((style or "").lower().split())


def _team_key(team):
    return " ".join((team or "").lower().split())


def _candidate_label(candidate):
    candidate_path = Path(candidate)
    if candidate in VERSIONS:
        return candidate
    return candidate_path.stem if candidate_path.exists() else candidate


def _load_path_agent(path, config, module_suffix):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Candidate file not found: {path}")
    module_name = f"_past_opponent_candidate_{path.stem}_{module_suffix}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw_agent = getattr(module, "agent")
    signature = inspect.signature(raw_agent)
    accepts_config = any(param.kind == inspect.Parameter.VAR_POSITIONAL for param in signature.parameters.values())
    accepts_config = accepts_config or len(signature.parameters) >= 2

    def agent(obs):
        if accepts_config:
            return raw_agent(obs, config)
        return raw_agent(obs)

    return agent


def _make_candidate_factory(candidate):
    if candidate in VERSIONS:
        return lambda config, suffix: make_version(candidate, config)
    return lambda config, suffix: _load_path_agent(candidate, config, suffix)


def _timed(agent, timings):
    def wrapped(obs):
        start = time.perf_counter()
        action = agent(obs)
        timings.append((time.perf_counter() - start) * 1000.0)
        return action

    return wrapped


def _load_historical_cases(db, max_cases):
    rows = db.execute(
        """
        SELECT
          e.id,
          e.submission_id,
          COALESCE(t.label, 'Submission ' || e.submission_id),
          e.opponent_team_name,
          e.result,
          e.reward_delta,
          f.opponent_opening_style,
          f.diagnosis_title,
          f.diagnosis_summary
        FROM kaggle_episodes e
        JOIN kaggle_episode_findings f ON f.episode_id = e.id
        LEFT JOIN kaggle_submission_tags t ON t.submission_id = e.submission_id
        WHERE COALESCE(t.is_tracked, 0) = 1
          AND f.finding_status = 'replay_backed'
          AND f.opponent_opening_style IS NOT NULL
          AND TRIM(f.opponent_opening_style) != ''
        ORDER BY
          CASE WHEN e.result = 'loss' THEN 0 ELSE 1 END,
          e.created_at DESC,
          ABS(COALESCE(e.reward_delta, 0)) DESC
        LIMIT ?
        """,
        (max_cases,),
    ).fetchall()
    cases = []
    skipped = []
    for row in rows:
        style = row[6]
        archetype = TEAM_ARCHETYPE_OVERRIDES.get(_team_key(row[3]))
        if archetype is None:
            archetype = OPPONENT_ARCHETYPES.get(_style_key(style))
        if archetype is None:
            skipped.append((row[0], style))
            continue
        cases.append({
            "episode_id": row[0],
            "submission_id": row[1],
            "submission_label": row[2],
            "opponent_team_name": row[3],
            "historical_result": row[4],
            "historical_delta": row[5],
            "opponent_opening_style": style,
            "diagnosis_title": row[7],
            "diagnosis_summary": row[8],
            "archetype": archetype,
        })
    return cases, skipped


def _insert_case(db, run_id, case):
    cursor = db.execute(
        """
        INSERT INTO past_opponent_benchmark_cases(
          run_id, episode_id, submission_id, submission_label, opponent_team_name,
          historical_result, historical_delta, opponent_opening_style,
          diagnosis_title, diagnosis_summary, mapped_archetype,
          archetype_description
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            run_id,
            case["episode_id"],
            case["submission_id"],
            case["submission_label"],
            case["opponent_team_name"],
            case["historical_result"],
            case["historical_delta"],
            case["opponent_opening_style"],
            case["diagnosis_title"],
            case["diagnosis_summary"],
            case["archetype"]["label"],
            case["archetype"]["description"],
        ),
    )
    return cursor.lastrowid


def _status(final, player):
    state = final[player]
    return getattr(state, "status", None)


def _reward(final, player):
    return float(getattr(final[player], "reward", 0.0) or 0.0)


def _run_game(candidate_factory, opponent_factory, config, seed, candidate_player, suffix):
    game_config = dict(config)
    game_config["seed"] = seed
    timings = []
    candidate = _timed(candidate_factory(game_config, suffix), timings)
    opponent = opponent_factory(game_config)
    agents = [None, None]
    agents[candidate_player] = candidate
    agents[1 - candidate_player] = opponent
    start = time.perf_counter()
    env = make("kaggriculture", configuration=game_config, debug=False)
    env.run(agents)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    final = env.steps[-1]
    candidate_reward = _reward(final, candidate_player)
    opponent_reward = _reward(final, 1 - candidate_player)
    delta = candidate_reward - opponent_reward
    result = "win" if delta > 0 else ("loss" if delta < 0 else "tie")
    return {
        "seed": seed,
        "candidate_player": candidate_player,
        "candidate_reward": candidate_reward,
        "opponent_reward": opponent_reward,
        "reward_delta": delta,
        "result": result,
        "elapsed_ms": elapsed_ms,
        "candidate_status": _status(final, candidate_player),
        "opponent_status": _status(final, 1 - candidate_player),
        "candidate_avg_turn_ms": sum(timings) / len(timings) if timings else 0.0,
        "candidate_max_turn_ms": max(timings) if timings else 0.0,
    }


def _insert_game(db, run_id, case_id, result):
    db.execute(
        """
        INSERT INTO past_opponent_benchmark_games(
          run_id, case_id, seed, candidate_player, candidate_reward,
          opponent_reward, reward_delta, result, elapsed_ms, candidate_status,
          opponent_status, candidate_avg_turn_ms, candidate_max_turn_ms
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            run_id,
            case_id,
            result["seed"],
            result["candidate_player"],
            result["candidate_reward"],
            result["opponent_reward"],
            result["reward_delta"],
            result["result"],
            result["elapsed_ms"],
            result["candidate_status"],
            result["opponent_status"],
            result["candidate_avg_turn_ms"],
            result["candidate_max_turn_ms"],
        ),
    )


def _summaries(db, run_id):
    rows = db.execute(
        """
        SELECT
          c.episode_id,
          c.submission_label,
          c.opponent_team_name,
          c.historical_result,
          c.historical_delta,
          c.opponent_opening_style,
          c.mapped_archetype,
          COUNT(g.id) AS games,
          SUM(CASE WHEN g.result = 'win' THEN 1 ELSE 0 END) AS wins,
          SUM(CASE WHEN g.result = 'loss' THEN 1 ELSE 0 END) AS losses,
          SUM(CASE WHEN g.result = 'tie' THEN 1 ELSE 0 END) AS ties,
          AVG(g.reward_delta) AS avg_delta,
          AVG(g.candidate_reward) AS avg_candidate_reward,
          AVG(g.opponent_reward) AS avg_opponent_reward,
          MAX(g.candidate_max_turn_ms) AS max_turn_ms
        FROM past_opponent_benchmark_cases c
        JOIN past_opponent_benchmark_games g ON g.case_id = c.id
        WHERE c.run_id = ?
        GROUP BY c.id
        ORDER BY
          CASE WHEN c.historical_result = 'loss' THEN 0 ELSE 1 END,
          c.historical_delta ASC,
          c.episode_id DESC
        """,
        (run_id,),
    ).fetchall()
    return [
        {
            "episode_id": row[0],
            "submission_label": row[1],
            "opponent_team_name": row[2],
            "historical_result": row[3],
            "historical_delta": row[4],
            "opponent_opening_style": row[5],
            "mapped_archetype": row[6],
            "games": row[7],
            "wins": row[8] or 0,
            "losses": row[9] or 0,
            "ties": row[10] or 0,
            "avg_delta": row[11],
            "avg_candidate_reward": row[12],
            "avg_opponent_reward": row[13],
            "max_turn_ms": row[14],
        }
        for row in rows
    ]


def _write_csv(path, summaries):
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summaries[0].keys()) if summaries else [
            "episode_id",
            "submission_label",
            "opponent_team_name",
            "historical_result",
            "historical_delta",
            "opponent_opening_style",
            "mapped_archetype",
            "games",
            "wins",
            "losses",
            "ties",
            "avg_delta",
            "avg_candidate_reward",
            "avg_opponent_reward",
            "max_turn_ms",
        ])
        writer.writeheader()
        writer.writerows(summaries)


def _print_summary(run_id, summaries, skipped):
    print(f"Past-opponent benchmark run #{run_id}")
    if skipped:
        skipped_text = ", ".join(f"{episode}:{style}" for episode, style in skipped)
        print(f"Skipped unmapped opponent styles: {skipped_text}")
    if not summaries:
        print("No mapped replay-backed historical opponent cases were available.")
        return
    print(
        f"{'episode':>9}  {'past':>10}  {'opponent':22s}  {'style':22s}  "
        f"{'local record':>12}  {'avg delta':>10}  {'avg reward':>10}  {'max turn':>9}"
    )
    for row in summaries:
        record = f"{row['wins']}-{row['losses']}-{row['ties']}"
        past = f"{row['historical_result']} {row['historical_delta']:+.0f}"
        print(
            f"{row['episode_id']:>9}  {past:>10}  "
            f"{(row['opponent_team_name'] or 'Unknown')[:22]:22s}  "
            f"{(row['opponent_opening_style'] or 'Unknown')[:22]:22s}  "
            f"{record:>12}  {row['avg_delta']:>+10.0f}  "
            f"{row['avg_candidate_reward']:>10.0f}  {row['max_turn_ms']:>8.1f}ms"
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--candidate", default=DEFAULT_CANDIDATE)
    parser.add_argument("--seeds", type=int, default=2)
    parser.add_argument("--max-cases", type=int, default=8)
    parser.add_argument("--seed-start", type=int, default=BASE_SEED)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--react-snapshot", type=Path, default=DEFAULT_REACT_SNAPSHOT)
    parser.add_argument("--refresh-react-snapshot", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--notes", default="Past opponent archetypes from replay-backed Kaggle findings.")
    args = parser.parse_args()

    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(args.db, timeout=30)
    db.execute("PRAGMA busy_timeout = 30000")
    db.executescript(SCHEMA)

    cases, skipped = _load_historical_cases(db, args.max_cases)
    candidate_label = _candidate_label(args.candidate)
    config = {"episodeSteps": EPISODE_STEPS}
    cursor = db.execute(
        """
        INSERT INTO past_opponent_benchmark_runs(
          candidate_label, seed_count, case_count, config_json, notes
        )
        VALUES(?,?,?,?,?)
        """,
        (
            candidate_label,
            args.seeds,
            len(cases),
            json.dumps({
                "episodeSteps": EPISODE_STEPS,
                "seedStart": args.seed_start,
                "pairedSides": True,
                "generatedAt": datetime.now().astimezone().isoformat(),
            }, sort_keys=True),
            args.notes,
        ),
    )
    run_id = cursor.lastrowid
    db.commit()

    candidate_factory = _make_candidate_factory(args.candidate)
    game_index = 0
    for case in cases:
        case_id = _insert_case(db, run_id, case)
        db.commit()
        for seed_offset in range(args.seeds):
            for candidate_player in (0, 1):
                seed = args.seed_start + seed_offset
                game_index += 1
                print(
                    f"[{game_index:03d}] episode={case['episode_id']} "
                    f"style={case['opponent_opening_style']} seed={seed} p{candidate_player}",
                    flush=True,
                )
                result = _run_game(
                    candidate_factory,
                    case["archetype"]["factory"],
                    config,
                    seed,
                    candidate_player,
                    f"{run_id}_{case_id}_{seed}_{candidate_player}",
                )
                _insert_game(db, run_id, case_id, result)
                db.commit()

    db.execute(
        "UPDATE past_opponent_benchmark_runs SET completed_at=CURRENT_TIMESTAMP WHERE id=?",
        (run_id,),
    )
    db.commit()
    summaries = _summaries(db, run_id)
    if args.csv is None:
        args.csv = Path(f".ladder/past-opponent-benchmark-{run_id}.csv")
    _write_csv(args.csv, summaries)
    if args.refresh_react_snapshot:
        export_snapshot(args.db, args.react_snapshot)
    db.close()

    _print_summary(run_id, summaries, skipped)
    print(f"CSV: {args.csv.resolve()}")
    if args.refresh_react_snapshot:
        print(f"React snapshot: {args.react_snapshot.resolve()}")


if __name__ == "__main__":
    main()
