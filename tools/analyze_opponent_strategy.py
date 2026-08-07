"""Create a reusable learning report from a stored Kaggle opponent replay."""
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path


DEFAULT_DB = Path(".ladder/ladder.sqlite3")
DEFAULT_OUTPUT_DIR = Path(".ladder/opponent-learning")


def _load_episode(db, episode_id, opponent):
    if episode_id is not None:
        row = db.execute(
            """
            SELECT e.id,e.created_at,e.opponent_team_name,e.our_agent_index,
                   e.opponent_agent_index,e.our_reward,e.opponent_reward,
                   e.reward_delta,e.result,e.replay_path,f.our_opening_style,
                   f.opponent_opening_style,f.diagnosis_title,f.diagnosis_summary
            FROM kaggle_episodes e
            JOIN kaggle_episode_findings f ON f.episode_id=e.id
            WHERE e.id=?
            """,
            (episode_id,),
        ).fetchone()
    else:
        row = db.execute(
            """
            SELECT e.id,e.created_at,e.opponent_team_name,e.our_agent_index,
                   e.opponent_agent_index,e.our_reward,e.opponent_reward,
                   e.reward_delta,e.result,e.replay_path,f.our_opening_style,
                   f.opponent_opening_style,f.diagnosis_title,f.diagnosis_summary
            FROM kaggle_episodes e
            JOIN kaggle_episode_findings f ON f.episode_id=e.id
            WHERE LOWER(e.opponent_team_name)=LOWER(?)
              AND e.replay_path IS NOT NULL
            ORDER BY e.created_at DESC
            LIMIT 1
            """,
            (opponent,),
        ).fetchone()
    if row is None:
        raise SystemExit("No replay-backed episode matched the requested opponent/episode.")
    keys = [
        "episode_id",
        "created_at",
        "opponent",
        "our_index",
        "opponent_index",
        "our_reward",
        "opponent_reward",
        "reward_delta",
        "result",
        "replay_path",
        "our_opening_style",
        "opponent_opening_style",
        "diagnosis_title",
        "diagnosis_summary",
    ]
    return dict(zip(keys, row))


def _action_counter(action):
    counts = Counter()
    if not isinstance(action, dict):
        return counts
    unit_actions = [action.get("farmer") or ["PASS"]] + list(action.get("hands") or [])
    for unit_action in unit_actions:
        if unit_action and unit_action[0] != "PASS":
            counts[f"unit_{unit_action[0]}"] += 1
    for order in action.get("market") or []:
        if not order:
            continue
        key = f"market_{order[0]}"
        if len(order) > 1:
            key += f"_{order[1]}"
        qty = order[2] if len(order) > 2 and isinstance(order[2], int) else 1
        counts[key] += qty
    return counts


def _first_events(rows):
    firsts = {}
    for row in rows:
        step, day, hour, our_json, opponent_json, _our_money, _opp_money = row
        for owner, payload in (("our", our_json), ("opponent", opponent_json)):
            action = json.loads(payload)
            for order in action.get("market") or []:
                if order:
                    key = (owner, "market", order[0], order[1] if len(order) > 1 else "")
                    firsts.setdefault(key, {"day": day, "hour": hour, "step": step, "action": order})
            unit_actions = [action.get("farmer") or ["PASS"]] + list(action.get("hands") or [])
            for unit_action in unit_actions:
                if unit_action and unit_action[0] != "PASS":
                    key = (owner, "unit", unit_action[0], unit_action[1] if len(unit_action) > 1 else "")
                    firsts.setdefault(key, {"day": day, "hour": hour, "step": step, "action": unit_action})
    return firsts


def _tile_summary(farm):
    plants = Counter()
    animals = Counter()
    structures = Counter()
    weeds = empty = locked = 0
    for row in farm["tiles"]:
        for tile in row:
            if tile == "LOCKED":
                locked += 1
            elif tile is None:
                empty += 1
            elif isinstance(tile, dict):
                kind = tile.get("kind")
                if kind == "PLANT":
                    plants[tile.get("crop")] += 1
                elif kind == "WEED":
                    weeds += 1
                elif kind in ("COOP", "PASTURE"):
                    structures[kind] += 1
                    if tile.get("animal"):
                        animals[tile["animal"]] += 1
    return {
        "plants": dict(plants),
        "animals": dict(animals),
        "structures": dict(structures),
        "weeds": weeds,
        "empty": empty,
        "locked": locked,
    }


def _daily_snapshots(replay, our_index, opponent_index):
    snapshots = []
    for states in replay.get("steps", []):
        state = states[our_index] or states[opponent_index]
        obs = state.get("observation") or {}
        if obs.get("hour") != 23:
            continue
        farms = obs.get("farms") or []
        row = {"day": obs.get("day")}
        for label, index in (("our", our_index), ("opponent", opponent_index)):
            farm = farms[index]
            summary = _tile_summary(farm)
            summary.update({
                "money": farm["money"],
                "land": len(farm["unlocked_quadrants"]),
                "workers": 1 + len(farm["hands"]),
            })
            row[label] = summary
        row["gap"] = row["our"]["money"] - row["opponent"]["money"]
        snapshots.append(row)
    return snapshots


def _phase_counts(rows):
    by_day = defaultdict(lambda: {"our": Counter(), "opponent": Counter()})
    for _step, day, _hour, our_json, opponent_json, _our_money, _opp_money in rows:
        by_day[day]["our"].update(_action_counter(json.loads(our_json)))
        by_day[day]["opponent"].update(_action_counter(json.loads(opponent_json)))
    phases = []
    for start in range(0, 30, 5):
        end = min(29, start + 4)
        phase = {"start": start, "end": end, "our": Counter(), "opponent": Counter()}
        for day in range(start, end + 1):
            phase["our"].update(by_day[day]["our"])
            phase["opponent"].update(by_day[day]["opponent"])
        phases.append(phase)
    return phases


def _fmt_money(value):
    return f"${value:,.0f}" if isinstance(value, (int, float)) else "-"


def _fmt_delta(value):
    return f"{value:+,.0f}" if isinstance(value, (int, float)) else "-"


def _event_text(firsts, owner, action_type, op, item=""):
    event = firsts.get((owner, action_type, op, item))
    if not event:
        return "not observed"
    return f"day {event['day']} hour {event['hour']} ({event['action']})"


def _compact_counts(counter, keys):
    parts = []
    for key in keys:
        value = counter.get(key, 0)
        if value:
            parts.append(f"{key.replace('market_', '').replace('unit_', '')}: {value}")
    return ", ".join(parts) or "-"


def _derive_lessons(meta, snapshots, firsts, phases):
    day0 = snapshots[0]
    flip = next((row for row in snapshots if row["gap"] < 0), None)
    trough = min(snapshots, key=lambda row: row["gap"])
    peak_opp_melon = max((row["opponent"]["plants"].get("MELON", 0) for row in snapshots), default=0)
    day_before_flip = snapshots[max(0, flip["day"] - 1)] if flip else None
    return {
        "what_they_did_right": [
            (
                f"Compressed setup: ended day 0 with {peak_opp_melon if peak_opp_melon < day0['opponent']['plants'].get('MELON', 0) else day0['opponent']['plants'].get('MELON', 0)} "
                f"melon plants, {day0['opponent']['workers']} workers, and only {_fmt_money(day0['opponent']['money'])} cash."
            ),
            (
                "Accepted a temporary cash deficit because melon payout timing was visible: "
                f"first melon sale was {_event_text(firsts, 'opponent', 'market', 'SELL', 'MELON')}."
            ),
            (
                f"Reinvested the first spike into expansion: first land buy was "
                f"{_event_text(firsts, 'opponent', 'market', 'BUY_LAND')} and they reached "
                f"{max(row['opponent']['land'] for row in snapshots)} land quadrants."
            ),
            (
                "Kept workers busy instead of idling: early phase opponent actions were "
                f"{_compact_counts(phases[0]['opponent'], ['market_HIRE', 'market_BUY_SEED_MELON', 'unit_PLANT', 'unit_WATER'])}."
            ),
        ],
        "what_we_were_missing": [
            (
                f"Our old opener stayed on {day0['our']['land']} land quadrant and "
                f"{sum(day0['our']['animals'].values())} animals while Bugmaker filled crop tiles."
            ),
            (
                f"We led by {_fmt_delta(day_before_flip['gap']) if day_before_flip else '-'} before the first spike, "
                f"then trailed by {_fmt_delta(flip['gap']) if flip else '-'} on day {flip['day'] if flip else '-'}."
            ),
            (
                f"The worst gap was {_fmt_delta(trough['gap'])} on day {trough['day']}; "
                "stable livestock income could not catch the second crop wave."
            ),
            (
                "The missing behavior was not simply 'copy melon'; it was capital recycling: "
                "early labor -> dense planting -> harvest spike -> land expansion -> second wave."
            ),
        ],
        "model_actions": [
            "Keep Bugmaker as a named past-opponent benchmark case.",
            "Keep multi-worker melon in the candidate pool because it represents the same economic pattern.",
            "Do not add a duplicate Bugmaker candidate to live planning; duplicates increase replan time without new behavior.",
            "Use the replay lesson to test whether a challenger can survive day-10/day-20 crop payout waves.",
        ],
    }


def _build_report(meta, snapshots, firsts, phases, lessons):
    lines = [
        f"# Opponent Learning: {meta['opponent']} episode {meta['episode_id']}",
        "",
        f"- Result: {meta['result']} ({_fmt_delta(meta['reward_delta'])}); us {_fmt_money(meta['our_reward'])}, opponent {_fmt_money(meta['opponent_reward'])}",
        f"- Opening matchup: {meta['our_opening_style']} vs {meta['opponent_opening_style']}",
        f"- Diagnosis: {meta['diagnosis_title']}",
        "",
        "## What They Did Right",
    ]
    lines.extend(f"- {item}" for item in lessons["what_they_did_right"])
    lines.extend(["", "## What We Were Missing"])
    lines.extend(f"- {item}" for item in lessons["what_we_were_missing"])
    lines.extend(["", "## What To Keep In The Model"])
    lines.extend(f"- {item}" for item in lessons["model_actions"])
    lines.extend(["", "## Key Timeline"])
    timeline_days = set(range(0, 13)) | {16, 19, 20, 21, 22, 23, 29}
    lines.append("| Day | Gap | Our farm | Opponent farm |")
    lines.append("|---:|---:|---|---|")
    for row in snapshots:
        if row["day"] not in timeline_days:
            continue
        our = row["our"]
        opp = row["opponent"]
        our_desc = (
            f"{_fmt_money(our['money'])}, land {our['land']}, workers {our['workers']}, "
            f"plants {our['plants'] or {}}, animals {our['animals'] or {}}"
        )
        opp_desc = (
            f"{_fmt_money(opp['money'])}, land {opp['land']}, workers {opp['workers']}, "
            f"plants {opp['plants'] or {}}, animals {opp['animals'] or {}}"
        )
        lines.append(f"| {row['day']} | {_fmt_delta(row['gap'])} | {our_desc} | {opp_desc} |")
    lines.extend(["", "## Phase Action Counts"])
    keys = [
        "market_HIRE",
        "market_BUY_SEED_MELON",
        "market_BUY_SEED_WHEAT",
        "market_BUY_LAND",
        "market_SELL_MELON",
        "market_SELL_WHEAT",
        "unit_PLANT",
        "unit_WATER",
        "unit_HARVEST",
        "unit_DIG",
    ]
    for phase in phases:
        lines.append(
            f"- Days {phase['start']:02d}-{phase['end']:02d}: "
            f"{_compact_counts(phase['opponent'], keys)}"
        )
    lines.append("")
    return "\n".join(lines)


def analyze(db_path, episode_id=None, opponent=None, output_dir=DEFAULT_OUTPUT_DIR):
    db = sqlite3.connect(db_path)
    meta = _load_episode(db, episode_id, opponent)
    rows = db.execute(
        """
        SELECT step_index,day,hour,our_action_json,opponent_action_json,our_money,opponent_money
        FROM kaggle_episode_steps
        WHERE episode_id=?
        ORDER BY step_index
        """,
        (meta["episode_id"],),
    ).fetchall()
    replay = json.loads(Path(meta["replay_path"]).read_text())
    snapshots = _daily_snapshots(replay, meta["our_index"], meta["opponent_index"])
    firsts = _first_events(rows)
    phases = _phase_counts(rows)
    lessons = _derive_lessons(meta, snapshots, firsts, phases)
    report = _build_report(meta, snapshots, firsts, phases, lessons)

    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in meta["opponent"]).strip("-")
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_path = output_dir / f"{slug}-{meta['episode_id']}.md"
    json_path = output_dir / f"{slug}-{meta['episode_id']}.json"
    markdown_path.write_text(report)
    json_path.write_text(json.dumps({
        "meta": meta,
        "snapshots": snapshots,
        "lessons": lessons,
        "phases": [
            {
                "start": phase["start"],
                "end": phase["end"],
                "our": dict(phase["our"]),
                "opponent": dict(phase["opponent"]),
            }
            for phase in phases
        ],
    }, indent=2, sort_keys=True))
    return markdown_path, json_path, lessons


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--episode-id", type=int)
    parser.add_argument("--opponent")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    if args.episode_id is None and not args.opponent:
        parser.error("provide --episode-id or --opponent")
    markdown_path, json_path, lessons = analyze(
        args.db,
        episode_id=args.episode_id,
        opponent=args.opponent,
        output_dir=args.output_dir,
    )
    print(f"Markdown: {markdown_path.resolve()}")
    print(f"JSON: {json_path.resolve()}")
    print("Top lesson:", lessons["what_we_were_missing"][-1])


if __name__ == "__main__":
    main()
