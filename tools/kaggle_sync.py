"""Sync Kaggle competition submissions and replay telemetry into SQLite."""

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from ladder_core import SCHEMA


ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / ".vendor"
if VENDOR.exists():
    sys.path.insert(0, str(VENDOR))

from kaggle.api.kaggle_api_extended import KaggleApi  # noqa: E402
from export_react_dashboard_snapshot import export_snapshot  # noqa: E402
from ladder_dashboard import generate_dashboard  # noqa: E402
from kaggle_findings import analyze_episode_steps, metadata_only_finding  # noqa: E402


DEFAULT_COMPETITION = "kaggriculture"
DEFAULT_DB = Path(".ladder/ladder.sqlite3")
DEFAULT_ARTIFACTS = Path(".ladder/kaggle")
DEFAULT_DASHBOARD = Path(".ladder/dashboard.html")
DEFAULT_REACT_SNAPSHOT = Path("dashboard-react/src/generated/dashboardSnapshot.json")
DEFAULT_REACT_APP_DIR = Path("dashboard-react")
DEFAULT_ACTION = {"farmer": ["PASS"], "hands": [], "market": []}


def iso_or_none(value):
    return value.isoformat() if value is not None else None


def enum_name(value):
    return value.name if hasattr(value, "name") else (str(value) if value is not None else None)


def dump_json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def summarize_part(order):
    if not order:
        return ""
    if isinstance(order, list):
        return " ".join(str(item) for item in order)
    return str(order)


def summarize_hands(hands):
    if not hands:
        return ""
    return " | ".join(summarize_part(hand) or "PASS" for hand in hands)


def summarize_market(orders):
    if not orders:
        return ""
    rendered = [summarize_part(order) for order in orders[:3]]
    if len(orders) > 3:
        rendered.append(f"+{len(orders) - 3} more")
    return " | ".join(item for item in rendered if item)


def normalize_action(action):
    if not isinstance(action, dict):
        return dict(DEFAULT_ACTION)
    normalized = {
        "farmer": action.get("farmer") or ["PASS"],
        "hands": action.get("hands") or [],
        "market": action.get("market") or [],
    }
    if not isinstance(normalized["farmer"], list):
        normalized["farmer"] = ["PASS"]
    if not isinstance(normalized["hands"], list):
        normalized["hands"] = []
    if not isinstance(normalized["market"], list):
        normalized["market"] = []
    return normalized


def farm_money(farms, index):
    if 0 <= index < len(farms) and isinstance(farms[index], dict):
        return farms[index].get("money")
    return None


def parse_track_arg(value):
    if ":" in value:
        submission_id, label = value.split(":", 1)
    else:
        submission_id, label = value, ""
    return int(submission_id), label.strip()


def fetch_submissions(api, competition, page_size):
    submissions = []
    page = 1
    while True:
        batch = api.competition_submissions(
            competition,
            page_number=page,
            page_size=page_size,
        ) or []
        submissions.extend(batch)
        if len(batch) < page_size:
            break
        page += 1
    submissions.sort(key=lambda submission: submission.date or "", reverse=True)
    return submissions


def upsert_submission(db, competition, submission):
    db.execute(
        """
        INSERT INTO kaggle_submissions(
          id, competition_name, submitted_at, description, file_name, status,
          public_score, private_score, team_name, submitted_by, submitted_by_ref,
          total_bytes, url, synced_at
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(id) DO UPDATE SET
          competition_name=excluded.competition_name,
          submitted_at=excluded.submitted_at,
          description=excluded.description,
          file_name=excluded.file_name,
          status=excluded.status,
          public_score=excluded.public_score,
          private_score=excluded.private_score,
          team_name=excluded.team_name,
          submitted_by=excluded.submitted_by,
          submitted_by_ref=excluded.submitted_by_ref,
          total_bytes=excluded.total_bytes,
          url=excluded.url,
          synced_at=CURRENT_TIMESTAMP
        """,
        (
            submission.ref,
            competition,
            iso_or_none(submission.date),
            submission.description,
            submission.file_name,
            enum_name(submission.status),
            submission.public_score,
            submission.private_score,
            submission.team_name,
            submission.submitted_by,
            submission.submitted_by_ref,
            submission.total_bytes,
            submission.url,
        ),
    )


def apply_tracking(db, submissions, explicit_tracks, track_latest):
    existing = db.execute(
        "SELECT submission_id,label FROM kaggle_submission_tags WHERE is_tracked=1 ORDER BY sort_order, submission_id"
    ).fetchall()
    if explicit_tracks:
        tracked = explicit_tracks
    elif track_latest:
        latest = submissions[:track_latest]
        tracked = []
        auto_labels = ["Current", "Previous"]
        for index, submission in enumerate(latest):
            label = auto_labels[index] if index < len(auto_labels) else f"Tracked {index + 1}"
            tracked.append((submission.ref, label))
    elif existing:
        return [submission_id for submission_id, _label in existing]
    else:
        latest = submissions[:2]
        auto_labels = ["Current", "Previous"]
        tracked = [
            (submission.ref, auto_labels[index] if index < len(auto_labels) else f"Tracked {index + 1}")
            for index, submission in enumerate(latest)
        ]

    db.execute("DELETE FROM kaggle_submission_tags")
    for sort_order, (submission_id, label) in enumerate(tracked, start=1):
        db.execute(
            """
            INSERT INTO kaggle_submission_tags(submission_id, label, is_tracked, sort_order, updated_at)
            VALUES(?,?,1,?,CURRENT_TIMESTAMP)
            ON CONFLICT(submission_id) DO UPDATE SET
              label=excluded.label,
              is_tracked=1,
              sort_order=excluded.sort_order,
              updated_at=CURRENT_TIMESTAMP
            """,
            (submission_id, label or f"Submission {submission_id}", sort_order),
        )
    return [submission_id for submission_id, _label in tracked]


def latest_episode_ids(episodes, limit):
    if limit <= 0:
        return set()
    return {episode.id for episode in episodes[:limit]}


def ensure_replay(api, episode_id, replay_dir, refresh):
    replay_dir.mkdir(parents=True, exist_ok=True)
    replay_path = replay_dir / f"episode-{episode_id}-replay.json"
    if refresh or not replay_path.exists():
        api.competition_episode_replay(episode_id, path=str(replay_dir), quiet=True)
        return replay_path, True
    return replay_path, False


def ensure_logs(api, episode_id, agent_index, logs_dir, refresh):
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_path = logs_dir / f"episode-{episode_id}-agent-{agent_index}-logs.json"
    if refresh or not log_path.exists():
        api.competition_episode_agent_logs(episode_id, agent_index, path=str(logs_dir), quiet=True)
        return log_path, True
    return log_path, False


def load_replay(path):
    if not path.exists():
        return None
    return json.loads(path.read_text())


def upsert_episode(db, competition, submission_id, episode, our_agent, opponent_agent,
                   replay, replay_path, our_log_path, opponent_log_path):
    statuses = replay.get("statuses") if isinstance(replay, dict) else None
    our_status = None
    opponent_status = None
    if isinstance(statuses, list):
        if 0 <= our_agent.index < len(statuses):
            our_status = statuses[our_agent.index]
        if opponent_agent and 0 <= opponent_agent.index < len(statuses):
            opponent_status = statuses[opponent_agent.index]
    reward_delta = our_agent.reward - (opponent_agent.reward if opponent_agent else 0.0)
    result = "win" if reward_delta > 0 else ("loss" if reward_delta < 0 else "tie")
    replay_info = replay.get("info", {}) if isinstance(replay, dict) else {}
    step_count = len(replay.get("steps", [])) if isinstance(replay, dict) else 0
    db.execute(
        """
        INSERT INTO kaggle_episodes(
          id, competition_name, submission_id, created_at, ended_at, state, episode_type,
          resolved_seed, our_agent_index, opponent_agent_index, our_submission_id,
          opponent_submission_id, our_team_name, opponent_team_name, our_team_id,
          opponent_team_id, our_reward, opponent_reward, reward_delta, result,
          our_status, opponent_status, step_count, replay_path, our_log_path,
          opponent_log_path, replay_synced_at
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(id) DO UPDATE SET
          competition_name=excluded.competition_name,
          submission_id=excluded.submission_id,
          created_at=excluded.created_at,
          ended_at=excluded.ended_at,
          state=excluded.state,
          episode_type=excluded.episode_type,
          resolved_seed=excluded.resolved_seed,
          our_agent_index=excluded.our_agent_index,
          opponent_agent_index=excluded.opponent_agent_index,
          our_submission_id=excluded.our_submission_id,
          opponent_submission_id=excluded.opponent_submission_id,
          our_team_name=excluded.our_team_name,
          opponent_team_name=excluded.opponent_team_name,
          our_team_id=excluded.our_team_id,
          opponent_team_id=excluded.opponent_team_id,
          our_reward=excluded.our_reward,
          opponent_reward=excluded.opponent_reward,
          reward_delta=excluded.reward_delta,
          result=excluded.result,
          our_status=excluded.our_status,
          opponent_status=excluded.opponent_status,
          step_count=excluded.step_count,
          replay_path=excluded.replay_path,
          our_log_path=excluded.our_log_path,
          opponent_log_path=excluded.opponent_log_path,
          replay_synced_at=CURRENT_TIMESTAMP
        """,
        (
            episode.id,
            competition,
            submission_id,
            iso_or_none(episode.create_time),
            iso_or_none(episode.end_time),
            enum_name(episode.state),
            enum_name(episode.type),
            replay_info.get("seed"),
            our_agent.index,
            opponent_agent.index if opponent_agent else 1 - our_agent.index,
            our_agent.submission_id,
            opponent_agent.submission_id if opponent_agent else None,
            our_agent.team_name,
            opponent_agent.team_name if opponent_agent else None,
            our_agent.team_id,
            opponent_agent.team_id if opponent_agent else None,
            our_agent.reward,
            opponent_agent.reward if opponent_agent else None,
            reward_delta,
            result,
            our_status or enum_name(our_agent.state),
            opponent_status or (enum_name(opponent_agent.state) if opponent_agent else None),
            step_count,
            str(replay_path) if replay_path else None,
            str(our_log_path) if our_log_path else None,
            str(opponent_log_path) if opponent_log_path else None,
        ),
    )
    for agent in episode.agents:
        db.execute(
            """
            INSERT INTO kaggle_episode_agents(
              episode_id, agent_index, submission_id, team_id, team_name, reward, state
            )
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(episode_id, agent_index) DO UPDATE SET
              submission_id=excluded.submission_id,
              team_id=excluded.team_id,
              team_name=excluded.team_name,
              reward=excluded.reward,
              state=excluded.state
            """,
            (
                episode.id,
                agent.index,
                agent.submission_id,
                agent.team_id,
                agent.team_name,
                agent.reward,
                enum_name(agent.state),
            ),
        )
    return step_count


def sync_episode_steps(db, episode_id, replay, our_index, opponent_index):
    steps = replay.get("steps", []) if isinstance(replay, dict) else []
    db.execute("DELETE FROM kaggle_episode_steps WHERE episode_id=?", (episode_id,))
    rows = []
    for step_index, states in enumerate(steps):
        if not isinstance(states, list):
            continue
        if max(our_index, opponent_index) >= len(states):
            continue
        our_state = states[our_index] or {}
        opponent_state = states[opponent_index] or {}
        observation = our_state.get("observation") or {}
        market = observation.get("market") or {}
        town = observation.get("town") or {}
        farms = observation.get("farms") or []
        our_action = normalize_action(our_state.get("action"))
        opponent_action = normalize_action(opponent_state.get("action"))
        rows.append(
            (
                episode_id,
                step_index,
                observation.get("day", 0) or 0,
                observation.get("hour", 0) or 0,
                dump_json(our_action),
                dump_json(opponent_action),
                summarize_part(our_action.get("farmer")),
                summarize_part(opponent_action.get("farmer")),
                summarize_hands(our_action.get("hands")),
                summarize_hands(opponent_action.get("hands")),
                summarize_market(our_action.get("market")),
                summarize_market(opponent_action.get("market")),
                farm_money(farms, our_index),
                farm_money(farms, opponent_index),
                dump_json(market.get("prices") or {}),
                dump_json(market.get("inventory") or {}),
                dump_json(town.get("unlocked_shops") or []),
            )
        )
    db.executemany(
        """
        INSERT INTO kaggle_episode_steps(
          episode_id, step_index, day, hour, our_action_json, opponent_action_json,
          our_farmer_action, opponent_farmer_action, our_hands_action, opponent_hands_action,
          our_market_action, opponent_market_action, our_money, opponent_money,
          market_prices_json, market_inventory_json, town_shops_json
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        rows,
    )


def sync_episode_findings(db, episode_id, submission_id, result, reward_delta, our_reward,
                          opponent_reward, replay_backed):
    if replay_backed:
        step_rows = db.execute(
            """
            SELECT step_index, day, our_farmer_action, our_market_action, our_hands_action,
                   opponent_farmer_action, opponent_market_action, opponent_hands_action,
                   our_money, opponent_money
            FROM kaggle_episode_steps
            WHERE episode_id=?
            ORDER BY step_index
            """,
            (episode_id,),
        ).fetchall()
        finding = analyze_episode_steps(step_rows, result, reward_delta) if step_rows else metadata_only_finding(
            result, reward_delta, our_reward, opponent_reward
        )
        if not step_rows:
            finding["finding_status"] = "step_data_missing"
            finding["diagnosis_title"] = "Replay captured, step breakdown missing"
    else:
        finding = metadata_only_finding(result, reward_delta, our_reward, opponent_reward)

    db.execute(
        """
        INSERT INTO kaggle_episode_findings(
          episode_id, submission_id, result, finding_status, diagnosis_title, diagnosis_summary,
          our_opening_style, opponent_opening_style, our_signature_json, opponent_signature_json,
          daily_gap_json, first_trailing_day, first_leading_day, peak_gap_day, peak_gap,
          trough_gap_day, trough_gap, biggest_swing_day, biggest_swing_value,
          lesson_1, lesson_2, lesson_3, updated_at
        )
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(episode_id) DO UPDATE SET
          submission_id=excluded.submission_id,
          result=excluded.result,
          finding_status=excluded.finding_status,
          diagnosis_title=excluded.diagnosis_title,
          diagnosis_summary=excluded.diagnosis_summary,
          our_opening_style=excluded.our_opening_style,
          opponent_opening_style=excluded.opponent_opening_style,
          our_signature_json=excluded.our_signature_json,
          opponent_signature_json=excluded.opponent_signature_json,
          daily_gap_json=excluded.daily_gap_json,
          first_trailing_day=excluded.first_trailing_day,
          first_leading_day=excluded.first_leading_day,
          peak_gap_day=excluded.peak_gap_day,
          peak_gap=excluded.peak_gap,
          trough_gap_day=excluded.trough_gap_day,
          trough_gap=excluded.trough_gap,
          biggest_swing_day=excluded.biggest_swing_day,
          biggest_swing_value=excluded.biggest_swing_value,
          lesson_1=excluded.lesson_1,
          lesson_2=excluded.lesson_2,
          lesson_3=excluded.lesson_3,
          updated_at=CURRENT_TIMESTAMP
        """,
        (
            episode_id,
            submission_id,
            result,
            finding["finding_status"],
            finding["diagnosis_title"],
            finding["diagnosis_summary"],
            finding["our_opening_style"],
            finding["opponent_opening_style"],
            finding["our_signature_json"],
            finding["opponent_signature_json"],
            finding["daily_gap_json"],
            finding["first_trailing_day"],
            finding["first_leading_day"],
            finding["peak_gap_day"],
            finding["peak_gap"],
            finding["trough_gap_day"],
            finding["trough_gap"],
            finding["biggest_swing_day"],
            finding["biggest_swing_value"],
            finding["lesson_1"],
            finding["lesson_2"],
            finding["lesson_3"],
        ),
    )


def build_react_app(app_dir):
    package_json = app_dir / "package.json"
    if not package_json.exists():
        raise SystemExit(f"React app build requested, but {package_json} was not found.")
    subprocess.run(
        ["npm", "run", "build"],
        cwd=app_dir,
        check=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--competition", default=DEFAULT_COMPETITION)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--artifacts-dir", type=Path, default=DEFAULT_ARTIFACTS)
    parser.add_argument("--dashboard", type=Path, default=DEFAULT_DASHBOARD)
    parser.add_argument("--react-snapshot", type=Path, default=DEFAULT_REACT_SNAPSHOT)
    parser.add_argument("--react-app-dir", type=Path, default=DEFAULT_REACT_APP_DIR)
    parser.add_argument("--page-size", type=int, default=20)
    parser.add_argument("--max-episodes", type=int, default=12)
    parser.add_argument("--artifact-episodes", type=int, default=4)
    parser.add_argument("--episodes-scope", choices=("tracked", "all"), default="tracked")
    parser.add_argument("--track", action="append", default=[], help="submission_id[:Label]")
    parser.add_argument("--track-latest", type=int, default=2)
    parser.add_argument("--download-replays", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--download-logs", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--refresh-artifacts", action="store_true")
    parser.add_argument("--refresh-dashboard", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--refresh-react-snapshot", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--build-react-app", action=argparse.BooleanOptionalAction, default=False)
    args = parser.parse_args()

    args.db.parent.mkdir(parents=True, exist_ok=True)
    args.artifacts_dir.mkdir(parents=True, exist_ok=True)

    db = sqlite3.connect(args.db, timeout=30)
    db.execute("PRAGMA busy_timeout = 30000")
    db.executescript(SCHEMA)
    cursor = db.execute(
        "INSERT INTO kaggle_sync_runs(competition_name, notes) VALUES(?,?)",
        (
            args.competition,
            f"episodes_scope={args.episodes_scope} track_latest={args.track_latest}",
        ),
    )
    sync_run_id = cursor.lastrowid
    db.commit()

    api = KaggleApi()
    api.authenticate()
    submissions = fetch_submissions(api, args.competition, args.page_size)
    if not submissions:
        raise SystemExit(f"No Kaggle submissions found for {args.competition!r}.")

    for submission in submissions:
        upsert_submission(db, args.competition, submission)
    explicit_tracks = [parse_track_arg(value) for value in args.track]
    tracked_ids = apply_tracking(db, submissions, explicit_tracks, args.track_latest)
    db.commit()

    if args.episodes_scope == "tracked":
        target_submissions = [submission for submission in submissions if submission.ref in set(tracked_ids)]
    else:
        target_submissions = submissions

    synced_episodes = 0
    downloaded_replays = 0
    downloaded_logs = 0
    for submission in target_submissions:
        submission_id = submission.ref
        episodes = api.competition_list_episodes(submission_id) or []
        episodes = episodes[: args.max_episodes]
        materialized_ids = latest_episode_ids(episodes, args.artifact_episodes)
        replay_dir = args.artifacts_dir / f"submission-{submission_id}" / "replays"
        logs_dir = args.artifacts_dir / f"submission-{submission_id}" / "logs"

        for episode in episodes:
            our_agent = next(
                (agent for agent in episode.agents if agent.submission_id == submission_id),
                None,
            )
            if our_agent is None:
                continue
            opponent_agents = [agent for agent in episode.agents if agent.index != our_agent.index]
            opponent_agent = opponent_agents[0] if opponent_agents else None

            replay = None
            replay_path = None
            if args.download_replays and episode.id in materialized_ids:
                replay_path, replay_fetched = ensure_replay(
                    api, episode.id, replay_dir, args.refresh_artifacts
                )
                replay = load_replay(replay_path)
                if replay_fetched:
                    downloaded_replays += 1
            elif (replay_dir / f"episode-{episode.id}-replay.json").exists():
                replay_path = replay_dir / f"episode-{episode.id}-replay.json"
                replay = load_replay(replay_path)

            our_log_path = None
            opponent_log_path = None
            if args.download_logs and episode.id in materialized_ids:
                our_log_path, fetched = ensure_logs(
                    api, episode.id, our_agent.index, logs_dir, args.refresh_artifacts
                )
                downloaded_logs += int(fetched)
                if opponent_agent is not None:
                    opponent_log_path, fetched = ensure_logs(
                        api, episode.id, opponent_agent.index, logs_dir, args.refresh_artifacts
                    )
                    downloaded_logs += int(fetched)
            else:
                candidate = logs_dir / f"episode-{episode.id}-agent-{our_agent.index}-logs.json"
                if candidate.exists():
                    our_log_path = candidate
                if opponent_agent is not None:
                    candidate = logs_dir / f"episode-{episode.id}-agent-{opponent_agent.index}-logs.json"
                    if candidate.exists():
                        opponent_log_path = candidate

            upsert_episode(
                db,
                args.competition,
                submission_id,
                episode,
                our_agent,
                opponent_agent,
                replay,
                replay_path,
                our_log_path,
                opponent_log_path,
            )
            replay_backed = False
            if replay is not None and opponent_agent is not None:
                sync_episode_steps(db, episode.id, replay, our_agent.index, opponent_agent.index)
                replay_backed = True
            sync_episode_findings(
                db,
                episode.id,
                submission_id,
                "win" if our_agent.reward > (opponent_agent.reward if opponent_agent else 0.0) else (
                    "loss" if our_agent.reward < (opponent_agent.reward if opponent_agent else 0.0) else "tie"
                ),
                our_agent.reward - (opponent_agent.reward if opponent_agent else 0.0),
                our_agent.reward,
                opponent_agent.reward if opponent_agent else None,
                replay_backed,
            )
            synced_episodes += 1
        db.commit()

    db.execute(
        """
        UPDATE kaggle_sync_runs
        SET completed_at=CURRENT_TIMESTAMP,
            synced_submissions=?,
            synced_episodes=?,
            downloaded_replays=?,
            downloaded_logs=?
        WHERE id=?
        """,
        (
            len(submissions),
            synced_episodes,
            downloaded_replays,
            downloaded_logs,
            sync_run_id,
        ),
    )
    db.commit()

    if args.refresh_dashboard:
        path = generate_dashboard(args.db, args.dashboard)
        print(f"Dashboard: {path}")
    if args.refresh_react_snapshot:
        snapshot_path = export_snapshot(args.db, args.react_snapshot)
        print(f"React snapshot: {snapshot_path}")
    if args.build_react_app:
        build_react_app(args.react_app_dir)
        print(f"React build: {(args.react_app_dir / 'dist' / 'index.html').resolve()}")
    print(f"Database: {args.db.resolve()}")
    print(f"Tracked submissions: {tracked_ids}")
    print(f"Synced submissions: {len(submissions)}")
    print(f"Synced episodes: {synced_episodes}")
    print(f"Downloaded replays: {downloaded_replays}")
    print(f"Downloaded logs: {downloaded_logs}")


if __name__ == "__main__":
    main()
