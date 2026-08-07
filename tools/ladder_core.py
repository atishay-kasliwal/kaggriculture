"""Shared ladder database schema and rating helpers."""

import math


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
CREATE TABLE IF NOT EXISTS kaggle_sync_runs (
  id INTEGER PRIMARY KEY,
  competition_name TEXT NOT NULL,
  started_at TEXT DEFAULT CURRENT_TIMESTAMP,
  completed_at TEXT,
  synced_submissions INTEGER NOT NULL DEFAULT 0,
  synced_episodes INTEGER NOT NULL DEFAULT 0,
  downloaded_replays INTEGER NOT NULL DEFAULT 0,
  downloaded_logs INTEGER NOT NULL DEFAULT 0,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS kaggle_submissions (
  id INTEGER PRIMARY KEY,
  competition_name TEXT NOT NULL,
  submitted_at TEXT,
  description TEXT,
  file_name TEXT,
  status TEXT,
  public_score TEXT,
  private_score TEXT,
  team_name TEXT,
  submitted_by TEXT,
  submitted_by_ref TEXT,
  total_bytes INTEGER NOT NULL DEFAULT 0,
  url TEXT,
  synced_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS kaggle_submission_tags (
  submission_id INTEGER PRIMARY KEY,
  label TEXT,
  is_tracked INTEGER NOT NULL DEFAULT 1,
  sort_order INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(submission_id) REFERENCES kaggle_submissions(id)
);
CREATE TABLE IF NOT EXISTS kaggle_episodes (
  id INTEGER PRIMARY KEY,
  competition_name TEXT NOT NULL,
  submission_id INTEGER NOT NULL,
  created_at TEXT,
  ended_at TEXT,
  state TEXT,
  episode_type TEXT,
  resolved_seed INTEGER,
  our_agent_index INTEGER NOT NULL,
  opponent_agent_index INTEGER NOT NULL,
  our_submission_id INTEGER,
  opponent_submission_id INTEGER,
  our_team_name TEXT,
  opponent_team_name TEXT,
  our_team_id INTEGER,
  opponent_team_id INTEGER,
  our_reward REAL,
  opponent_reward REAL,
  reward_delta REAL,
  result TEXT,
  our_status TEXT,
  opponent_status TEXT,
  step_count INTEGER NOT NULL DEFAULT 0,
  replay_path TEXT,
  our_log_path TEXT,
  opponent_log_path TEXT,
  replay_synced_at TEXT,
  FOREIGN KEY(submission_id) REFERENCES kaggle_submissions(id)
);
CREATE TABLE IF NOT EXISTS kaggle_episode_agents (
  episode_id INTEGER NOT NULL,
  agent_index INTEGER NOT NULL,
  submission_id INTEGER,
  team_id INTEGER,
  team_name TEXT,
  reward REAL,
  state TEXT,
  PRIMARY KEY(episode_id, agent_index),
  FOREIGN KEY(episode_id) REFERENCES kaggle_episodes(id)
);
CREATE TABLE IF NOT EXISTS kaggle_episode_steps (
  episode_id INTEGER NOT NULL,
  step_index INTEGER NOT NULL,
  day INTEGER NOT NULL,
  hour INTEGER NOT NULL,
  our_action_json TEXT NOT NULL,
  opponent_action_json TEXT NOT NULL,
  our_farmer_action TEXT,
  opponent_farmer_action TEXT,
  our_hands_action TEXT,
  opponent_hands_action TEXT,
  our_market_action TEXT,
  opponent_market_action TEXT,
  our_money REAL,
  opponent_money REAL,
  market_prices_json TEXT NOT NULL,
  market_inventory_json TEXT NOT NULL,
  town_shops_json TEXT NOT NULL,
  PRIMARY KEY(episode_id, step_index),
  FOREIGN KEY(episode_id) REFERENCES kaggle_episodes(id)
);
CREATE TABLE IF NOT EXISTS kaggle_episode_findings (
  episode_id INTEGER PRIMARY KEY,
  submission_id INTEGER NOT NULL,
  result TEXT,
  finding_status TEXT NOT NULL DEFAULT 'metadata_only',
  diagnosis_title TEXT,
  diagnosis_summary TEXT,
  our_opening_style TEXT,
  opponent_opening_style TEXT,
  our_signature_json TEXT NOT NULL DEFAULT '[]',
  opponent_signature_json TEXT NOT NULL DEFAULT '[]',
  daily_gap_json TEXT NOT NULL DEFAULT '[]',
  first_trailing_day INTEGER,
  first_leading_day INTEGER,
  peak_gap_day INTEGER,
  peak_gap REAL,
  trough_gap_day INTEGER,
  trough_gap REAL,
  biggest_swing_day INTEGER,
  biggest_swing_value REAL,
  lesson_1 TEXT,
  lesson_2 TEXT,
  lesson_3 TEXT,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(episode_id) REFERENCES kaggle_episodes(id),
  FOREIGN KEY(submission_id) REFERENCES kaggle_submissions(id)
);
CREATE INDEX IF NOT EXISTS idx_kaggle_submissions_competition
  ON kaggle_submissions(competition_name, submitted_at DESC);
CREATE INDEX IF NOT EXISTS idx_kaggle_episodes_submission
  ON kaggle_episodes(submission_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_kaggle_steps_episode
  ON kaggle_episode_steps(episode_id, step_index);
CREATE INDEX IF NOT EXISTS idx_kaggle_findings_submission
  ON kaggle_episode_findings(submission_id, result, finding_status);
"""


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
