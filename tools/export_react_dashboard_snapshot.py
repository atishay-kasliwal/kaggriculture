"""Export a structured Kaggle dashboard snapshot for the React UI."""

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path


DEFAULT_DB = Path(".ladder/ladder.sqlite3")
DEFAULT_OUTPUT = Path("dashboard-react/src/generated/dashboardSnapshot.json")


def table_exists(db, table):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def has_kaggle_data(db):
    return table_exists(db, "kaggle_submissions") and db.execute(
        "SELECT COUNT(*) FROM kaggle_submissions"
    ).fetchone()[0] > 0


def parse_score(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_json_list(value):
    if not value:
        return []
    try:
        loaded = json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    return loaded if isinstance(loaded, list) else []


def latest_kaggle_sync(db):
    if not table_exists(db, "kaggle_sync_runs"):
        return None
    row = db.execute(
        "SELECT started_at,completed_at,synced_submissions,synced_episodes,downloaded_replays,downloaded_logs "
        "FROM kaggle_sync_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    return {
        "startedAt": row[0],
        "completedAt": row[1],
        "syncedSubmissions": row[2],
        "syncedEpisodes": row[3],
        "downloadedReplays": row[4],
        "downloadedLogs": row[5],
    }


def tracked_submissions(db):
    if not table_exists(db, "kaggle_submission_tags"):
        return []
    rows = db.execute(
        """
        SELECT s.id,COALESCE(t.label,'Submission ' || s.id),COALESCE(t.sort_order,999),
               s.description,s.submitted_at,s.public_score,s.private_score,s.status,
               COUNT(e.id),SUM(CASE WHEN e.result='win' THEN 1 ELSE 0 END),
               SUM(CASE WHEN e.result='tie' THEN 1 ELSE 0 END),
               AVG(e.our_reward),AVG(e.reward_delta)
        FROM kaggle_submissions s
        JOIN kaggle_submission_tags t ON t.submission_id=s.id
        LEFT JOIN kaggle_episodes e ON e.submission_id=s.id
        WHERE t.is_tracked=1
        GROUP BY s.id,t.label,t.sort_order,s.description,s.submitted_at,s.public_score,
                 s.private_score,s.status
        ORDER BY t.sort_order,s.submitted_at DESC
        """
    ).fetchall()
    submissions = []
    for row in rows:
        submission_id, label, sort_order, description, submitted_at, public_score, private_score, status, episodes, wins, ties, avg_reward, avg_delta = row
        latest_episode = db.execute(
            "SELECT opponent_team_name,reward_delta,created_at FROM kaggle_episodes "
            "WHERE submission_id=? ORDER BY created_at DESC LIMIT 1",
            (submission_id,),
        ).fetchone()
        top_farmer = db.execute(
            "SELECT our_farmer_action,COUNT(*) n FROM kaggle_episode_steps s "
            "JOIN kaggle_episodes e ON e.id=s.episode_id WHERE e.submission_id=? "
            "AND step_index BETWEEN 1 AND 24 AND our_farmer_action IS NOT NULL "
            "AND our_farmer_action<>'' AND our_farmer_action<>'PASS' "
            "GROUP BY our_farmer_action ORDER BY n DESC LIMIT 1",
            (submission_id,),
        ).fetchone()
        top_market = db.execute(
            "SELECT our_market_action,COUNT(*) n FROM kaggle_episode_steps s "
            "JOIN kaggle_episodes e ON e.id=s.episode_id WHERE e.submission_id=? "
            "AND step_index BETWEEN 1 AND 24 AND our_market_action IS NOT NULL "
            "AND our_market_action<>'' GROUP BY our_market_action ORDER BY n DESC LIMIT 1",
            (submission_id,),
        ).fetchone()
        latest_finding = db.execute(
            "SELECT diagnosis_title,diagnosis_summary FROM kaggle_episode_findings "
            "WHERE submission_id=? ORDER BY episode_id DESC LIMIT 1",
            (submission_id,),
        ).fetchone() if table_exists(db, "kaggle_episode_findings") else None
        replay_findings = db.execute(
            "SELECT COUNT(*) FROM kaggle_episode_findings WHERE submission_id=? AND finding_status='replay_backed'",
            (submission_id,),
        ).fetchone()[0] if table_exists(db, "kaggle_episode_findings") else 0
        metadata_findings = db.execute(
            "SELECT COUNT(*) FROM kaggle_episode_findings WHERE submission_id=? AND finding_status<>'replay_backed'",
            (submission_id,),
        ).fetchone()[0] if table_exists(db, "kaggle_episode_findings") else 0
        submissions.append({
            "id": submission_id,
            "label": label,
            "sortOrder": sort_order,
            "description": description or "No submission note recorded.",
            "submittedAt": submitted_at,
            "publicScore": parse_score(public_score),
            "privateScore": parse_score(private_score),
            "status": status,
            "episodes": episodes or 0,
            "wins": wins or 0,
            "ties": ties or 0,
            "losses": max(0, (episodes or 0) - (wins or 0) - (ties or 0)),
            "avgReward": avg_reward,
            "avgDelta": avg_delta,
            "latestOpponent": latest_episode[0] if latest_episode else None,
            "latestDelta": latest_episode[1] if latest_episode else None,
            "latestEpisodeAt": latest_episode[2] if latest_episode else None,
            "topFarmer": top_farmer[0] if top_farmer else None,
            "topMarket": top_market[0] if top_market else None,
            "latestFindingTitle": latest_finding[0] if latest_finding else None,
            "latestFindingSummary": latest_finding[1] if latest_finding else None,
            "replayFindings": replay_findings,
            "metadataFindings": metadata_findings,
        })
    return submissions


def hero_summary(submissions, sync):
    if not submissions:
        return {}
    leader = max(
        submissions,
        key=lambda item: (item["publicScore"] is not None, item["publicScore"] or float("-inf")),
    )
    freshest = max(submissions, key=lambda item: item["submittedAt"] or "")
    return {
        "leaderLabel": leader["label"],
        "leaderScore": leader["publicScore"],
        "freshestLabel": freshest["label"],
        "freshestSubmittedAt": freshest["submittedAt"],
        "copy": (
            f"{leader['label']} currently holds the strongest synced public score, while "
            f"{freshest['label']} is the newest tracked build."
        ),
        "sync": sync or {},
    }


def recent_matchups(db):
    rows = db.execute(
        """
        SELECT COALESCE(t.label,'Submission ' || e.submission_id),e.created_at,e.opponent_team_name,
               e.our_reward,e.opponent_reward,e.reward_delta,e.result,e.replay_path
        FROM kaggle_episodes e
        LEFT JOIN kaggle_submission_tags t ON t.submission_id=e.submission_id
        WHERE COALESCE(t.is_tracked,0)=1
        ORDER BY e.created_at DESC LIMIT 20
        """
    ).fetchall()
    return [
        {
            "label": row[0],
            "createdAt": row[1],
            "opponent": row[2],
            "ourReward": row[3],
            "opponentReward": row[4],
            "delta": row[5],
            "result": row[6],
            "hasReplay": bool(row[7]),
        }
        for row in rows
    ]


def submission_intel(db, submissions):
    if not table_exists(db, "kaggle_episode_findings"):
        return []
    intel = []
    for submission in submissions:
        latest = db.execute(
            """
            SELECT diagnosis_title,diagnosis_summary,daily_gap_json,our_opening_style,
                   opponent_opening_style,finding_status
            FROM kaggle_episode_findings
            WHERE submission_id=?
            ORDER BY episode_id DESC LIMIT 1
            """,
            (submission["id"],),
        ).fetchone()
        recurring_threat = db.execute(
            """
            SELECT opponent_opening_style,COUNT(*)
            FROM kaggle_episode_findings
            WHERE submission_id=? AND result='loss' AND opponent_opening_style IS NOT NULL
            GROUP BY opponent_opening_style ORDER BY COUNT(*) DESC LIMIT 1
            """,
            (submission["id"],),
        ).fetchone()
        recurring_strength = db.execute(
            """
            SELECT our_opening_style,COUNT(*)
            FROM kaggle_episode_findings
            WHERE submission_id=? AND result='win' AND our_opening_style IS NOT NULL
            GROUP BY our_opening_style ORDER BY COUNT(*) DESC LIMIT 1
            """,
            (submission["id"],),
        ).fetchone()
        intel.append({
            "submissionId": submission["id"],
            "label": submission["label"],
            "description": submission["description"],
            "findingsCount": submission["replayFindings"] + submission["metadataFindings"],
            "replayFindings": submission["replayFindings"],
            "metadataFindings": submission["metadataFindings"],
            "latestFindingTitle": latest[0] if latest else None,
            "latestFindingSummary": latest[1] if latest else None,
            "dailyGap": parse_json_list(latest[2] if latest else None),
            "ourOpeningStyle": latest[3] if latest else None,
            "opponentOpeningStyle": latest[4] if latest else None,
            "findingStatus": latest[5] if latest else None,
            "recurringThreat": recurring_threat[0] if recurring_threat else None,
            "recurringStrength": recurring_strength[0] if recurring_strength else None,
        })
    return intel


def findings_ledger(db):
    if not table_exists(db, "kaggle_episode_findings"):
        return []
    rows = db.execute(
        """
        SELECT COALESCE(t.label,'Submission ' || e.submission_id),e.created_at,e.opponent_team_name,
               e.result,e.reward_delta,f.diagnosis_title,f.diagnosis_summary,
               f.our_opening_style,f.opponent_opening_style,f.biggest_swing_day,
               f.biggest_swing_value,f.finding_status
        FROM kaggle_episodes e
        JOIN kaggle_episode_findings f ON f.episode_id=e.id
        LEFT JOIN kaggle_submission_tags t ON t.submission_id=e.submission_id
        WHERE COALESCE(t.is_tracked,0)=1
        ORDER BY e.created_at DESC LIMIT 24
        """
    ).fetchall()
    return [
        {
            "label": row[0],
            "createdAt": row[1],
            "opponent": row[2],
            "result": row[3],
            "delta": row[4],
            "title": row[5],
            "summary": row[6],
            "ourOpeningStyle": row[7],
            "opponentOpeningStyle": row[8],
            "biggestSwingDay": row[9],
            "biggestSwingValue": row[10],
            "findingStatus": row[11],
        }
        for row in rows
    ]


def film_notes(db):
    if not table_exists(db, "kaggle_episode_findings"):
        return []
    rows = db.execute(
        """
        SELECT COALESCE(t.label,'Submission ' || e.submission_id),s.description,e.opponent_team_name,
               e.created_at,e.reward_delta,e.result,f.finding_status,f.diagnosis_title,
               f.diagnosis_summary,f.our_opening_style,f.opponent_opening_style,
               f.our_signature_json,f.opponent_signature_json,f.daily_gap_json,
               f.peak_gap,f.trough_gap,f.biggest_swing_day,f.biggest_swing_value,
               f.lesson_1,f.lesson_2,f.lesson_3
        FROM kaggle_episodes e
        JOIN kaggle_episode_findings f ON f.episode_id=e.id
        JOIN kaggle_submissions s ON s.id=e.submission_id
        LEFT JOIN kaggle_submission_tags t ON t.submission_id=e.submission_id
        WHERE COALESCE(t.is_tracked,0)=1
        ORDER BY e.created_at DESC LIMIT 12
        """
    ).fetchall()
    notes = []
    for row in rows:
        notes.append({
            "label": row[0],
            "description": row[1],
            "opponent": row[2],
            "createdAt": row[3],
            "delta": row[4],
            "result": row[5],
            "findingStatus": row[6],
            "title": row[7],
            "summary": row[8],
            "ourOpeningStyle": row[9],
            "opponentOpeningStyle": row[10],
            "ourSignature": parse_json_list(row[11]),
            "opponentSignature": parse_json_list(row[12]),
            "dailyGap": parse_json_list(row[13]),
            "peakGap": row[14],
            "troughGap": row[15],
            "biggestSwingDay": row[16],
            "biggestSwingValue": row[17],
            "lessons": [lesson for lesson in row[18:21] if lesson],
        })
    return notes


def opening_books(db, submissions):
    books = []
    for submission in submissions:
        episode = db.execute(
            "SELECT id,opponent_team_name,result,reward_delta,created_at FROM kaggle_episodes "
            "WHERE submission_id=? AND replay_path IS NOT NULL ORDER BY created_at DESC LIMIT 1",
            (submission["id"],),
        ).fetchone()
        if episode is None:
            books.append({
                "label": submission["label"],
                "description": submission["description"],
                "hasReplay": False,
            })
            continue
        steps = db.execute(
            "SELECT step_index,our_farmer_action,our_market_action,our_hands_action,"
            "opponent_farmer_action,opponent_market_action,opponent_hands_action "
            "FROM kaggle_episode_steps WHERE episode_id=? AND step_index BETWEEN 1 AND 12 ORDER BY step_index",
            (episode[0],),
        ).fetchall()
        books.append({
            "label": submission["label"],
            "description": submission["description"],
            "opponent": episode[1],
            "result": episode[2],
            "delta": episode[3],
            "createdAt": episode[4],
            "hasReplay": True,
            "steps": [
                {
                    "step": row[0],
                    "ourFarmer": row[1],
                    "ourMarket": row[2],
                    "ourHands": row[3],
                    "opponentFarmer": row[4],
                    "opponentMarket": row[5],
                    "opponentHands": row[6],
                }
                for row in steps
            ],
        })
    return books


def historical_opponent_cases(db):
    if not table_exists(db, "kaggle_episode_findings"):
        return []
    rows = db.execute(
        """
        SELECT COALESCE(t.label,'Submission ' || e.submission_id),e.id,e.created_at,
               e.opponent_team_name,e.result,e.reward_delta,f.opponent_opening_style,
               f.diagnosis_title
        FROM kaggle_episodes e
        JOIN kaggle_episode_findings f ON f.episode_id=e.id
        LEFT JOIN kaggle_submission_tags t ON t.submission_id=e.submission_id
        WHERE COALESCE(t.is_tracked,0)=1
          AND f.finding_status='replay_backed'
          AND f.opponent_opening_style IS NOT NULL
          AND TRIM(f.opponent_opening_style) != ''
        ORDER BY CASE WHEN e.result='loss' THEN 0 ELSE 1 END,e.created_at DESC
        LIMIT 12
        """
    ).fetchall()
    return [
        {
            "label": row[0],
            "episodeId": row[1],
            "createdAt": row[2],
            "opponent": row[3],
            "result": row[4],
            "delta": row[5],
            "opponentOpeningStyle": row[6],
            "title": row[7],
        }
        for row in rows
    ]


def past_opponent_benchmark(db):
    historical_cases = historical_opponent_cases(db)
    if not table_exists(db, "past_opponent_benchmark_runs"):
        return {
            "available": False,
            "historicalCases": historical_cases,
            "comparisonRows": [],
            "rows": [],
        }
    run = db.execute(
        """
        SELECT id,started_at,completed_at,candidate_label,seed_count,case_count,notes
        FROM past_opponent_benchmark_runs
        ORDER BY id DESC LIMIT 1
        """
    ).fetchone()
    if run is None:
        return {
            "available": False,
            "historicalCases": historical_cases,
            "comparisonRows": [],
            "rows": [],
        }
    comparison_rows = db.execute(
        """
        WITH latest AS (
          SELECT candidate_label,MAX(id) AS run_id
          FROM past_opponent_benchmark_runs
          WHERE completed_at IS NOT NULL
          GROUP BY candidate_label
        )
        SELECT
          r.candidate_label,
          r.id,
          r.completed_at,
          r.seed_count,
          r.case_count,
          COUNT(g.id) AS games,
          SUM(CASE WHEN g.result='win' THEN 1 ELSE 0 END) AS wins,
          SUM(CASE WHEN g.result='loss' THEN 1 ELSE 0 END) AS losses,
          SUM(CASE WHEN g.result='tie' THEN 1 ELSE 0 END) AS ties,
          AVG(g.reward_delta) AS avg_delta,
          AVG(g.candidate_reward) AS avg_candidate_reward,
          AVG(g.opponent_reward) AS avg_opponent_reward,
          MAX(g.candidate_max_turn_ms) AS max_turn_ms
        FROM latest
        JOIN past_opponent_benchmark_runs r ON r.id=latest.run_id
        LEFT JOIN past_opponent_benchmark_games g ON g.run_id=r.id
        GROUP BY r.id
        ORDER BY avg_delta DESC,r.candidate_label ASC
        """
    ).fetchall()
    rows = db.execute(
        """
        SELECT
          c.episode_id,
          c.submission_label,
          c.opponent_team_name,
          c.historical_result,
          c.historical_delta,
          c.opponent_opening_style,
          c.diagnosis_title,
          c.mapped_archetype,
          c.archetype_description,
          COUNT(g.id) AS games,
          SUM(CASE WHEN g.result='win' THEN 1 ELSE 0 END) AS wins,
          SUM(CASE WHEN g.result='loss' THEN 1 ELSE 0 END) AS losses,
          SUM(CASE WHEN g.result='tie' THEN 1 ELSE 0 END) AS ties,
          AVG(g.reward_delta) AS avg_delta,
          AVG(g.candidate_reward) AS avg_candidate_reward,
          AVG(g.opponent_reward) AS avg_opponent_reward,
          MAX(g.candidate_max_turn_ms) AS max_turn_ms
        FROM past_opponent_benchmark_cases c
        LEFT JOIN past_opponent_benchmark_games g ON g.case_id=c.id
        WHERE c.run_id=?
        GROUP BY c.id
        ORDER BY CASE WHEN c.historical_result='loss' THEN 0 ELSE 1 END,
                 c.historical_delta ASC,c.episode_id DESC
        """,
        (run[0],),
    ).fetchall()
    return {
        "available": True,
        "run": {
            "id": run[0],
            "startedAt": run[1],
            "completedAt": run[2],
            "candidateLabel": run[3],
            "seedCount": run[4],
            "caseCount": run[5],
            "notes": run[6],
        },
        "historicalCases": historical_cases,
        "comparisonRows": [
            {
                "candidateLabel": row[0],
                "runId": row[1],
                "completedAt": row[2],
                "seedCount": row[3],
                "caseCount": row[4],
                "games": row[5] or 0,
                "wins": row[6] or 0,
                "losses": row[7] or 0,
                "ties": row[8] or 0,
                "avgDelta": row[9],
                "avgCandidateReward": row[10],
                "avgOpponentReward": row[11],
                "maxTurnMs": row[12],
            }
            for row in comparison_rows
        ],
        "rows": [
            {
                "episodeId": row[0],
                "label": row[1],
                "opponent": row[2],
                "historicalResult": row[3],
                "historicalDelta": row[4],
                "opponentOpeningStyle": row[5],
                "title": row[6],
                "mappedArchetype": row[7],
                "archetypeDescription": row[8],
                "games": row[9] or 0,
                "wins": row[10] or 0,
                "losses": row[11] or 0,
                "ties": row[12] or 0,
                "avgDelta": row[13],
                "avgCandidateReward": row[14],
                "avgOpponentReward": row[15],
                "maxTurnMs": row[16],
            }
            for row in rows
        ],
    }


def export_snapshot(db_path, output_path):
    db = sqlite3.connect(db_path, timeout=30)
    db.execute("PRAGMA busy_timeout = 30000")
    payload = {
        "generatedAt": datetime.now().astimezone().isoformat(),
        "mode": "empty",
        "hero": {},
        "sync": latest_kaggle_sync(db),
        "submissions": [],
        "recentMatchups": [],
        "submissionIntel": [],
        "findingsLedger": [],
        "filmNotes": [],
        "openingBooks": [],
        "pastOpponentBenchmark": {
            "available": False,
            "historicalCases": [],
            "comparisonRows": [],
            "rows": [],
        },
    }
    if has_kaggle_data(db):
        submissions = tracked_submissions(db)
        payload.update({
            "mode": "kaggle",
            "submissions": submissions,
            "hero": hero_summary(submissions, payload["sync"]),
            "recentMatchups": recent_matchups(db),
            "submissionIntel": submission_intel(db, submissions),
            "findingsLedger": findings_ledger(db),
            "filmNotes": film_notes(db),
            "openingBooks": opening_books(db, submissions),
            "pastOpponentBenchmark": past_opponent_benchmark(db),
        })
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2))
    return output_path.resolve()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(export_snapshot(args.db, args.output))


if __name__ == "__main__":
    main()
