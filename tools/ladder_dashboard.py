"""Generate a friendly, dependency-free HTML research dashboard."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import html
import json
import sqlite3
import time
from pathlib import Path

from ladder_core import bradley_terry


STYLE = """
:root{--bg:#e8dbc6;--paper:#f7f0e3;--paper-strong:#fcf7ee;--ink:#211a15;--muted:#6c6458;--line:#d7c4ad;
--forest:#28483b;--forest-soft:#e4eee8;--clay:#9b4f34;--clay-soft:#f5e3d9;--gold:#97752f;--gold-soft:#f3ead0;
--navy:#40566b;--navy-soft:#e3ebf2;--shadow:0 18px 42px rgba(74,52,34,.08)}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);background:
radial-gradient(circle at top left,rgba(255,255,255,.6),transparent 28%),
linear-gradient(180deg,#f3e8db 0%,#e4d4be 100%);
font:15px/1.55 "Avenir Next","Segoe UI","Helvetica Neue",sans-serif}
body:before{content:"";position:fixed;inset:0;pointer-events:none;background:
repeating-linear-gradient(90deg,rgba(255,255,255,.07) 0,rgba(255,255,255,.07) 1px,transparent 1px,transparent 128px),
linear-gradient(rgba(255,255,255,.12),rgba(255,255,255,0));mix-blend-mode:soft-light;opacity:.65}
.shell{position:relative;max-width:1520px;margin:auto;padding:30px 26px 42px}
.topbar{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin-bottom:20px;padding-bottom:16px;border-bottom:1px solid rgba(86,61,39,.12)}
h1,h2,h3{font-family:"Iowan Old Style","Palatino Linotype","Book Antiqua",Georgia,serif;letter-spacing:-.03em}
h1{font-size:34px;margin:0 0 6px}h2{font-size:22px;margin:0 0 6px}h3{font-size:17px;margin:0 0 4px}
p{margin:4px 0}.muted,.help{color:var(--muted)}.help{font-size:12px;margin-top:10px}
.meta,.pill,.badge,.kpi-label,th,.section-kicker{font-family:"SFMono-Regular","IBM Plex Mono","Menlo",monospace}
.meta{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}.pill,.badge{display:inline-flex;align-items:center;border-radius:999px;padding:6px 11px;font-size:11px;font-weight:700;white-space:nowrap;letter-spacing:.04em;text-transform:uppercase}
.pill{background:rgba(252,247,238,.88);border:1px solid rgba(88,65,44,.14)}.dot{width:8px;height:8px;border-radius:50%;background:#52a16f;margin-right:7px}
.hero{border-radius:24px;padding:26px 28px;box-shadow:var(--shadow);display:grid;grid-template-columns:1.65fr 1fr;gap:24px;margin-bottom:18px;overflow:hidden;position:relative}
.hero:after{content:"";position:absolute;right:-80px;top:-120px;width:260px;height:260px;border-radius:50%;background:rgba(255,255,255,.12)}
.hero.kaggle-hero{background:linear-gradient(135deg,#f8f1e6,#efe1cc);border:1px solid rgba(91,67,45,.14)}
.hero.local-hero{background:linear-gradient(135deg,#234437,#142920);color:#fff;border:1px solid rgba(255,255,255,.08)}
.hero.local-hero p{color:#d7e7de}.hero-note{background:rgba(255,255,255,.5);border:1px solid rgba(87,64,42,.12);border-radius:18px;padding:16px;backdrop-filter:blur(2px)}
.local-hero .hero-note{background:rgba(255,255,255,.12);border-color:rgba(255,255,255,.16);color:#fff}
.hero-note b{display:block;margin-bottom:8px}.section-kicker{display:inline-block;margin-bottom:12px;color:var(--gold)}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:14px;margin-bottom:18px}
.kpi,.card,.submission-card,.opening-card{background:var(--paper-strong);border:1px solid var(--line);border-radius:20px;box-shadow:var(--shadow)}
.kpi{padding:16px}.kpi-label{color:var(--muted);font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.08em}.kpi-value{font-size:28px;font-weight:800;letter-spacing:-.04em;margin:5px 0}.kpi-detail{font-size:12px;color:var(--muted)}
.messages{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:18px}
.message{border-radius:18px;padding:15px 16px;border:1px solid}.message.good{background:var(--forest-soft);border-color:#bed1c7}.message.warn{background:var(--gold-soft);border-color:#e4d4a6}.message.info{background:var(--navy-soft);border-color:#c6d5e5}
.message strong{display:block;margin-bottom:4px}
.submission-strip{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-bottom:18px}
.submission-card{padding:20px 20px 18px;position:relative;overflow:hidden}
.submission-card:before{content:"";position:absolute;left:0;top:0;bottom:0;width:7px;background:var(--forest)}
.submission-card.clay:before{background:var(--clay)}
.submission-card.gold:before{background:var(--gold)}
.submission-head{display:flex;align-items:flex-start;justify-content:space-between;gap:14px}
.submission-title{font-size:30px;line-height:1;margin-bottom:6px}
.submission-subtitle{color:var(--muted);max-width:42ch}
.submission-meta{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}
.metric-cluster{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:16px 0}
.metric-box{background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:12px 14px}
.metric-box small{display:block;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.06em}
.metric-box b{display:block;font-family:"Iowan Old Style","Palatino Linotype","Book Antiqua",Georgia,serif;font-size:22px;line-height:1.05;margin-top:6px}
.action-note{padding:12px 14px;border-radius:16px;background:rgba(255,255,255,.55);border:1px dashed rgba(86,61,39,.18);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:16px}.card{padding:19px;min-width:0}.span-4{grid-column:span 4}.span-5{grid-column:span 5}.span-6{grid-column:span 6}.span-7{grid-column:span 7}.span-8{grid-column:span 8}.span-12{grid-column:span 12}
.card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:13px}.card-head p{font-size:12px;color:var(--muted)}
.table-wrap{overflow:auto}
table{border-collapse:collapse;width:100%}th,td{padding:10px 8px;border-bottom:1px solid rgba(111,84,60,.12);text-align:right;vertical-align:top}th{color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.08em}th:first-child,td:first-child{text-align:left}
.bar-row{margin:12px 0}.bar-label{display:flex;justify-content:space-between;gap:10px;margin-bottom:5px}.track{height:10px;background:#eadfcd;border-radius:99px;overflow:hidden}.fill{height:100%;background:linear-gradient(90deg,#6d8ca3,#40566b);border-radius:99px}.fill.green{background:linear-gradient(90deg,#70a788,#28483b)}.fill.clay{background:linear-gradient(90deg,#ca7f5f,#9b4f34)}
.accepted{background:var(--forest-soft);color:var(--forest)}.rejected{background:var(--clay-soft);color:var(--clay)}.testing,.info{background:var(--navy-soft);color:var(--navy)}.planned,.inconclusive{background:var(--gold-soft);color:var(--gold)}
.winner{color:var(--forest);font-weight:800}.strategy{font-weight:700}.strategy small{display:block;color:var(--muted);font-weight:400}
.progress{height:8px;background:#e7dac5;border-radius:99px;overflow:hidden;margin-top:9px}.progress div{height:100%;background:linear-gradient(90deg,#c7a24a,#8f6f2c)}
.empty{padding:28px;text-align:center;color:var(--muted);background:rgba(255,255,255,.35);border-radius:16px;border:1px dashed rgba(91,66,44,.18)}
.callout{padding:11px 13px;border-left:3px solid var(--navy);background:var(--navy-soft);border-radius:8px;margin-top:12px;color:#334155}
.number-positive{color:var(--forest);font-weight:800}.number-negative{color:var(--clay);font-weight:800}
.scoreline{font-weight:700}.code-chip{display:inline-flex;align-items:center;border-radius:999px;padding:5px 10px;background:rgba(255,255,255,.62);border:1px solid rgba(86,61,39,.12);margin:0 6px 6px 0;font-size:12px}
.opening-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.opening-card{padding:18px 18px 12px}
.lesson-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.lesson-card{padding:18px}
.lesson-card p{margin:6px 0}
.lesson-meta{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0 14px}
.lesson-statline{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:14px 0}
.lesson-list{margin:12px 0 0;padding-left:18px}
.lesson-list li{margin:6px 0}
.insight-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.insight-card{padding:18px}
.spark-box{margin-top:12px;padding:12px 14px;border-radius:16px;border:1px solid var(--line);background:rgba(255,255,255,.48)}
.spark-box svg{height:72px}
.spark-caption{font-size:12px;color:var(--muted);margin-top:4px}
.ledger-summary{max-width:52ch}
.source-note{font-size:12px;color:var(--muted)}
.step-table td{font-size:13px}.step-table td:nth-child(1){white-space:nowrap;color:var(--muted)}.step-table td:nth-child(2),.step-table td:nth-child(3){text-align:left}
svg{width:100%;height:210px}.axis{stroke:#ccb89e}.line{fill:none;stroke-width:3}.legend{display:flex;gap:15px;flex-wrap:wrap;font-size:12px;margin-top:10px}
@media(max-width:1200px){.submission-strip,.opening-grid,.lesson-grid,.insight-grid{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,1fr)}.messages{grid-template-columns:1fr}.span-4,.span-5,.span-6,.span-7,.span-8{grid-column:span 12}.hero{grid-template-columns:1fr}}
@media(max-width:700px){.shell{padding:18px}.topbar{display:block}.meta{justify-content:flex-start;margin-top:12px}.kpis,.metric-cluster{grid-template-columns:1fr}.submission-title{font-size:26px}}
"""


def esc(value):
    return html.escape(str(value))


def latest_run(db):
    row = db.execute("SELECT MAX(id) FROM runs").fetchone()
    if not row or row[0] is None:
        raise SystemExit("database contains no ladder runs")
    return row[0]


def versions_for_run(db, run_id):
    row = db.execute("SELECT versions_json FROM runs WHERE id=?", (run_id,)).fetchone()
    if row is None:
        raise SystemExit(f"unknown run_id={run_id}")
    return json.loads(row[0])


def friendly_strategy(name):
    if not name:
        return "None"
    clean = name.removeprefix("genome_")
    if clean.startswith("quad_") or clean.startswith("triple_") or clean.startswith("dual_"):
        parts = clean.split("_")
        count_word = {"dual": "2-animal", "triple": "3-animal", "quad": "4-animal"}.get(parts[0], parts[0])
        animals = parts[1:]
        counts = Counter(animals)
        herd = " + ".join(f"{count} {animal.lower()}{'s' if count > 1 else ''}" for animal, count in counts.items())
        return f"{count_word} herd: {herd}"
    if "MELON" in clean and "q" in clean:
        return clean.replace("multi_worker_", "").replace("_", " ").title() + " expansion"
    return clean.replace("_", " ").title()


def delta_class(delta):
    return "number-positive" if delta > 0 else ("number-negative" if delta < 0 else "")


def trial_decision(promoted, bound):
    if promoted:
        return "accepted", "Promoted"
    if bound is None:
        return "testing", "Testing"
    return "rejected", "Not promoted"


def game_outcome(delta):
    if delta > 0:
        return "accepted", "Win"
    if delta < 0:
        return "rejected", "Loss"
    return "inconclusive", "Tie"


def planner_stats(db, run_id):
    rows = db.execute(
        "SELECT planner,COUNT(*),AVG(money),MIN(money),MAX(money),AVG(max_turn_ms),MAX(max_turn_ms),"
        "AVG(animals),AVG(land_quadrants),AVG(max_workers) FROM player_results "
        "JOIN games ON games.id=game_id WHERE run_id=? GROUP BY planner", (run_id,)
    ).fetchall()
    return {
        row[0]: {"games": row[1], "money": row[2], "min_money": row[3], "max_money": row[4],
                 "avg_runtime": row[5], "max_runtime": row[6], "animals": row[7],
                 "land": row[8], "workers": row[9]}
        for row in rows
    }


def win_counts(db, run_id, versions):
    counts = {version: {"wins": 0, "ties": 0, "games": 0} for version in versions}
    for p0, p1, s0, s1 in db.execute(
        "SELECT player0,player1,score0,score1 FROM games WHERE run_id=?", (run_id,)
    ):
        counts[p0]["games"] += 1
        counts[p1]["games"] += 1
        if s0 > s1:
            counts[p0]["wins"] += 1
        elif s1 > s0:
            counts[p1]["wins"] += 1
        else:
            counts[p0]["ties"] += 1
            counts[p1]["ties"] += 1
    return counts


def rating_history(db):
    histories = defaultdict(list)
    for run_id, versions_json in db.execute("SELECT id,versions_json FROM runs ORDER BY id"):
        versions = json.loads(versions_json)
        if len(versions) >= 2 and db.execute("SELECT COUNT(*) FROM games WHERE run_id=?", (run_id,)).fetchone()[0]:
            for planner, rating in bradley_terry(db, run_id, versions).items():
                histories[planner].append((run_id, rating))
    return histories


def line_chart(histories):
    points = [point for values in histories.values() for point in values]
    run_ids = {run for run, _rating in points}
    if len(run_ids) < 2:
        return "<div class='empty'><strong>History starts after the next league run.</strong><br>One run is a snapshot; two or more runs reveal a trend.</div>"
    colors = ["#2563eb", "#ea580c", "#16a34a", "#7c3aed"]
    min_run, max_run = min(x for x, _ in points), max(x for x, _ in points)
    min_rating, max_rating = min(y for _, y in points), max(y for _, y in points)
    paths, legend = [], []
    for index, (planner, values) in enumerate(sorted(histories.items())):
        color = colors[index % len(colors)]
        coords = [(35 + 530 * (run-min_run)/max(1,max_run-min_run), 185 - 150*(rating-min_rating)/max(1,max_rating-min_rating)) for run,rating in values]
        path = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i,(x,y) in enumerate(coords))
        paths.append(f"<path class='line' stroke='{color}' d='{path}'/>")
        legend.append(f"<span><b style='color:{color}'>●</b> {esc(planner.upper())}</span>")
    return "<svg viewBox='0 0 600 210'><line class='axis' x1='35' y1='185' x2='570' y2='185'/><line class='axis' x1='35' y1='25' x2='35' y2='185'/>"+"".join(paths)+"</svg><div class='legend'>"+"".join(legend)+"</div>"


def candidate_popularity(db, run_id):
    rows = db.execute(
        "SELECT chosen_strategy,COUNT(*) FROM decisions JOIN games ON games.id=game_id "
        "WHERE run_id=? GROUP BY chosen_strategy ORDER BY COUNT(*) DESC", (run_id,)
    ).fetchall()
    total = sum(count for _, count in rows) or 1
    return "".join(
        f"<div class='bar-row'><div class='bar-label'><span class='strategy'>{esc(friendly_strategy(name))}<small>{esc(name)}</small></span>"
        f"<b>{count/total:.0%}</b></div><div class='track'><div class='fill' style='width:{100*count/total:.1f}%'></div></div></div>"
        for name,count in rows
    ) or "<div class='empty'>No planning decisions recorded yet.</div>"


def runtime_bars(db, run_id):
    values = [row[0] for row in db.execute(
        "SELECT planning_time_ms FROM decisions JOIN games ON games.id=game_id WHERE run_id=? AND planning_time_ms IS NOT NULL", (run_id,)
    )]
    buckets = Counter(int(value//50)*50 for value in values)
    peak = max(buckets.values(), default=1)
    rows = "".join(
        f"<div class='bar-row'><div class='bar-label'><span>{start}–{start+49} ms</span><b>{count} decisions</b></div>"
        f"<div class='track'><div class='fill green' style='width:{100*count/peak:.1f}%'></div></div></div>"
        for start,count in sorted(buckets.items())
    )
    return rows or "<div class='empty'>Runtime data will appear after the first game.</div>"


def recent_games(db, run_id):
    rows = db.execute(
        "SELECT seed,player0,player1,score0,score1 FROM games WHERE run_id=? ORDER BY id DESC LIMIT 10", (run_id,)
    ).fetchall()
    body = []
    for seed,p0,p1,s0,s1 in rows:
        winner = p0 if s0 > s1 else (p1 if s1 > s0 else "Tie")
        body.append(f"<tr><td>{seed}</td><td>{esc(p0.upper())} ${s0:,.0f}</td><td>{esc(p1.upper())} ${s1:,.0f}</td><td class='winner'>{esc(winner.upper())}</td><td>{abs(s0-s1):,.0f}</td></tr>")
    return "".join(body)


def decision_table(db, run_id):
    rows = db.execute(
        "SELECT day,chosen_strategy,second_best_candidate,rollout_score_best,rollout_score_second,planning_time_ms "
        "FROM decisions JOIN games ON games.id=game_id WHERE run_id=? ORDER BY planning_time_ms DESC LIMIT 8", (run_id,)
    ).fetchall()
    return "".join(
        f"<tr><td>Day {day}</td><td><span class='strategy'>{esc(friendly_strategy(chosen))}</span></td>"
        f"<td>{esc(friendly_strategy(second))}</td><td class='number-positive'>+{(best-second_score):,.0f}</td><td>{runtime:.0f} ms</td></tr>"
        for day,chosen,second,best,second_score,runtime in rows if best is not None and second_score is not None
    )


def experiments_table(db):
    rows = db.execute(
        "SELECT id,title,status,planner_version,parent_id,hypothesis,notes FROM experiments ORDER BY created_at,id"
    ).fetchall()
    body = []
    for exp_id,title,status,planner,parent,hypothesis,notes in rows:
        explanation = hypothesis or "No hypothesis recorded."
        result = notes or "Awaiting results."
        body.append(
            f"<tr><td><b>{esc(exp_id)}</b><br><span class='muted'>{esc(parent or 'Root experiment')}</span></td>"
            f"<td><b>{esc(title)}</b><br><span class='muted'>{esc(explanation)}</span></td>"
            f"<td><span class='badge {esc(status)}'>{esc(status.title())}</span></td>"
            f"<td>{esc((planner or 'Candidate').upper())}</td><td>{esc(result)}</td></tr>"
        )
    return "".join(body)


def win_matrix(db, run_id, versions):
    wins, games = Counter(), Counter()
    for p0,p1,s0,s1 in db.execute("SELECT player0,player1,score0,score1 FROM games WHERE run_id=?", (run_id,)):
        games[p0,p1] += 1; games[p1,p0] += 1
        if s0>s1: wins[p0,p1] += 1
        elif s1>s0: wins[p1,p0] += 1
        else: wins[p0,p1] += .5; wins[p1,p0] += .5
    header = "<tr><th>Planner</th>"+"".join(f"<th>vs {esc(v.upper())}</th>" for v in versions)+"</tr>"
    rows=[]
    for left in versions:
        cells=["—" if left==right else (f"{wins[left,right]/games[left,right]:.0%}" if games[left,right] else "No games") for right in versions]
        rows.append(f"<tr><td><b>{esc(left.upper())}</b></td>"+"".join(f"<td>{cell}</td>" for cell in cells)+"</tr>")
    return header+"".join(rows)


def table_exists(db, table):
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def column_exists(db, table, column):
    return table_exists(db, table) and column in {
        row[1] for row in db.execute(f"PRAGMA table_info({table})")
    }


def has_kaggle_data(db):
    return table_exists(db, "kaggle_submissions") and db.execute(
        "SELECT COUNT(*) FROM kaggle_submissions"
    ).fetchone()[0] > 0


def fmt_timestamp(value):
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).strftime("%b %d, %Y · %H:%M")
    except ValueError:
        return esc(value)


def fmt_money(value):
    return "—" if value is None else f"${value:,.0f}"


def parse_score(value):
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def truncate_text(value, limit=140):
    if not value:
        return ""
    text = str(value)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def parse_json_list(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    return parsed if isinstance(parsed, list) else []


def finding_source_label(status):
    return {
        "replay_backed": "Replay-backed",
        "metadata_only": "Metadata only",
        "step_data_missing": "Replay pending",
    }.get(status or "", "Stored finding")


def sparkline_html(points, accent="forest"):
    values = []
    for point in points:
        if isinstance(point, dict) and isinstance(point.get("gap"), (int, float)):
            values.append(float(point["gap"]))
    if len(values) < 2:
        return "<div class='spark-box'><div class='source-note'>Gap curve appears after replay-backed day data is stored.</div></div>"
    width, height = 220.0, 72.0
    min_value = min(values + [0.0])
    max_value = max(values + [0.0])
    span = max(1.0, max_value - min_value)
    step = width / max(1, len(values) - 1)
    coords = []
    for index, value in enumerate(values):
        x = index * step
        y = height - ((value - min_value) / span) * height
        coords.append(f"{x:.1f},{y:.1f}")
    zero_y = height - ((0.0 - min_value) / span) * height
    color = {"forest": "#28483b", "clay": "#9b4f34", "gold": "#97752f"}.get(accent, "#40566b")
    return (
        "<div class='spark-box'>"
        f"<svg viewBox='0 0 {int(width)} {int(height)}' preserveAspectRatio='none'>"
        f"<line x1='0' y1='{zero_y:.1f}' x2='{width:.1f}' y2='{zero_y:.1f}' stroke='#ccb89e' stroke-dasharray='4 4'/>"
        f"<polyline fill='none' stroke='{color}' stroke-width='3' points='{' '.join(coords)}'/></svg>"
        "<div class='spark-caption'>Closing cash gap by day</div></div>"
    )


def move_summary(farmer, market, hands):
    parts = []
    if farmer and farmer != "PASS":
        parts.append(farmer)
    if market:
        parts.append(market)
    if hands:
        parts.append("Hands: " + hands)
    return " · ".join(parts) or "PASS"


def outcome_badge(result, delta):
    if result == "win":
        return "accepted", f"Win {delta:+,.0f}"
    if result == "loss":
        return "rejected", f"Loss {delta:+,.0f}"
    return "inconclusive", "Tie +0"


def latest_kaggle_sync(db):
    if not table_exists(db, "kaggle_sync_runs"):
        return None
    return db.execute(
        "SELECT started_at,completed_at,synced_submissions,synced_episodes,downloaded_replays "
        "FROM kaggle_sync_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()


def tracked_kaggle_submissions(db):
    if not table_exists(db, "kaggle_submission_tags"):
        return []
    findings_present = table_exists(db, "kaggle_episode_findings")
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
        findings_count = replay_findings = metadata_findings = 0
        latest_finding = None
        if findings_present:
            findings_count = db.execute(
                "SELECT COUNT(*) FROM kaggle_episode_findings WHERE submission_id=?",
                (submission_id,),
            ).fetchone()[0]
            replay_findings = db.execute(
                "SELECT COUNT(*) FROM kaggle_episode_findings WHERE submission_id=? AND finding_status='replay_backed'",
                (submission_id,),
            ).fetchone()[0]
            metadata_findings = db.execute(
                "SELECT COUNT(*) FROM kaggle_episode_findings WHERE submission_id=? AND finding_status<>'replay_backed'",
                (submission_id,),
            ).fetchone()[0]
            latest_finding = db.execute(
                "SELECT diagnosis_title,diagnosis_summary FROM kaggle_episode_findings "
                "WHERE submission_id=? ORDER BY episode_id DESC LIMIT 1",
                (submission_id,),
            ).fetchone()
        submissions.append({
            "id": submission_id,
            "label": label,
            "sort_order": sort_order,
            "description": description or "No submission note recorded.",
            "submitted_at": submitted_at,
            "public_score": public_score,
            "private_score": private_score,
            "status": status,
            "episodes": episodes or 0,
            "wins": wins or 0,
            "ties": ties or 0,
            "losses": max(0, (episodes or 0) - (wins or 0) - (ties or 0)),
            "avg_reward": avg_reward,
            "avg_delta": avg_delta,
            "latest_opponent": latest_episode[0] if latest_episode else None,
            "latest_delta": latest_episode[1] if latest_episode else None,
            "latest_episode_at": latest_episode[2] if latest_episode else None,
            "top_farmer": top_farmer[0] if top_farmer else None,
            "top_market": top_market[0] if top_market else None,
            "findings_count": findings_count,
            "replay_findings": replay_findings,
            "metadata_findings": metadata_findings,
            "latest_finding_title": latest_finding[0] if latest_finding else None,
            "latest_finding_summary": latest_finding[1] if latest_finding else None,
        })
    return submissions


def kaggle_submission_strip(db):
    submissions = tracked_kaggle_submissions(db)
    if not submissions:
        return ""
    cards = []
    accents = ["forest", "clay", "gold"]
    for index, submission in enumerate(submissions):
        accent = accents[index % len(accents)]
        public_score = parse_score(submission["public_score"])
        public_display = f"{public_score:.1f}" if public_score is not None else "—"
        avg_delta = submission["avg_delta"]
        delta_display = f"{avg_delta:+,.0f}" if avg_delta is not None else "—"
        cards.append(
            f"<article class='submission-card {accent}'>"
            f"<div class='submission-head'><div><span class='badge info'>{esc(submission['label'])}</span>"
            f"<div class='submission-title'>#{submission['id']}</div>"
            f"<p class='submission-subtitle'>{esc(submission['description'])}</p></div>"
            f"<div class='submission-meta'><span class='pill'>{esc(submission['status'] or 'UNKNOWN')}</span>"
            f"<span class='pill'>{fmt_timestamp(submission['submitted_at'])}</span></div></div>"
            f"<div class='metric-cluster'>"
            f"<div class='metric-box'><small>Public Score</small><b>{public_display}</b></div>"
            f"<div class='metric-box'><small>Episode Record</small><b>{submission['wins']}-{submission['losses']}-{submission['ties']}</b></div>"
            f"<div class='metric-box'><small>Avg Episode Delta</small><b>{delta_display}</b></div>"
            f"</div>"
            f"<div class='action-note'><b>Opening fingerprint</b><br>{esc(submission['top_farmer'] or 'PASS')}<br>"
            f"<span class='muted'>{esc(submission['top_market'] or 'No market pattern synced yet')}</span><br><br>"
            f"<b>Latest stored finding</b><br>{esc(submission['latest_finding_title'] or 'Awaiting stored analysis')}<br>"
            f"<span class='muted'>{esc(truncate_text(submission['latest_finding_summary'] or 'Run Kaggle sync with replay artifacts to materialize deeper film notes.'))}</span></div>"
            f"<div class='submission-meta'><span class='pill'>Latest opponent: {esc(submission['latest_opponent'] or '—')}</span>"
            f"<span class='pill'>Episodes synced: {submission['episodes']}</span>"
            f"<span class='pill'>Replay-backed findings: {submission['replay_findings']}</span></div>"
            f"</article>"
        )
    return "<section class='submission-strip'>" + "".join(cards) + "</section>"


def kaggle_recent_matchups(db):
    rows = db.execute(
        """
        SELECT COALESCE(t.label,'Submission ' || e.submission_id),e.created_at,e.opponent_team_name,
               e.our_reward,e.opponent_reward,e.reward_delta,e.result,e.replay_path
        FROM kaggle_episodes e
        LEFT JOIN kaggle_submission_tags t ON t.submission_id=e.submission_id
        WHERE COALESCE(t.is_tracked,0)=1
        ORDER BY e.created_at DESC LIMIT 12
        """
    ).fetchall()
    if not rows:
        return "<div class='empty'>Run <code>tools/kaggle_sync.py</code> to pull recent episodes.</div>"
    body = []
    for label, created_at, opponent, our_reward, opponent_reward, delta, result, replay_path in rows:
        badge_class, badge_label = outcome_badge(result, delta or 0)
        body.append(
            f"<tr><td><b>{esc(label)}</b><br><span class='muted'>{fmt_timestamp(created_at)}</span></td>"
            f"<td>{esc(opponent or 'Unknown opponent')}</td>"
            f"<td class='scoreline'>{fmt_money(our_reward)} vs {fmt_money(opponent_reward)}</td>"
            f"<td><span class='badge {badge_class}'>{badge_label}</span></td>"
            f"<td>{'Replay synced' if replay_path else 'Metadata only'}</td></tr>"
        )
    return (
        "<div class='table-wrap'><table><tr><th>Submission</th><th>Opponent</th><th>Scoreline</th>"
        "<th>Result</th><th>Artifacts</th></tr>" + "".join(body) + "</table></div>"
    )


def kaggle_action_fingerprints(db):
    tracked = tracked_kaggle_submissions(db)
    if not tracked:
        return "<div class='empty'>Action fingerprints appear after replay sync.</div>"
    sections = []
    for index, submission in enumerate(tracked):
        rows = db.execute(
            """
            SELECT our_farmer_action,COUNT(*) n
            FROM kaggle_episode_steps s
            JOIN kaggle_episodes e ON e.id=s.episode_id
            WHERE e.submission_id=? AND step_index BETWEEN 1 AND 72
              AND our_farmer_action IS NOT NULL AND our_farmer_action<>''
              AND our_farmer_action<>'PASS'
            GROUP BY our_farmer_action ORDER BY n DESC LIMIT 5
            """,
            (submission["id"],),
        ).fetchall()
        total = sum(count for _action, count in rows) or 1
        fill_class = "clay" if index % 2 else "green"
        bars = "".join(
            f"<div class='bar-row'><div class='bar-label'><span>{esc(action)}</span><b>{count/total:.0%}</b></div>"
            f"<div class='track'><div class='fill {fill_class}' style='width:{100*count/total:.1f}%'></div></div></div>"
            for action, count in rows
        ) or "<div class='empty'>No replay steps stored yet.</div>"
        sections.append(f"<h3>{esc(submission['label'])}</h3>{bars}")
    return "".join(sections)


def kaggle_submission_intel(db):
    if not table_exists(db, "kaggle_episode_findings"):
        return "<div class='empty'>Submission intel appears after stored findings are synced.</div>"
    tracked = tracked_kaggle_submissions(db)
    if not tracked:
        return "<div class='empty'>No tracked submissions found yet.</div>"
    accents = ["forest", "clay", "gold"]
    cards = []
    for index, submission in enumerate(tracked):
        accent = accents[index % len(accents)]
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
        daily_gap_json = latest[2] if latest else None
        style_note = ""
        if latest and (latest[3] or latest[4]):
            style_note = f"{latest[3] or 'Unknown'} vs {latest[4] or 'Unknown'}"
        cards.append(
            f"<article class='card insight-card'>"
            f"<div class='card-head'><div><h2>{esc(submission['label'])} Intel</h2>"
            f"<p>{esc(submission['description'])}</p></div>"
            f"<span class='badge info'>{submission['findings_count']} stored findings</span></div>"
            f"<div class='metric-cluster'>"
            f"<div class='metric-box'><small>Replay-backed</small><b>{submission['replay_findings']}</b></div>"
            f"<div class='metric-box'><small>Metadata only</small><b>{submission['metadata_findings']}</b></div>"
            f"<div class='metric-box'><small>Latest matchup</small><b>{esc(truncate_text(style_note or 'Awaiting replay breakdown', 24))}</b></div>"
            f"</div>"
            f"<p><b>{esc((latest[0] if latest else 'Awaiting stored analysis'))}</b></p>"
            f"<p class='ledger-summary'>{esc(truncate_text(latest[1] if latest else 'The sync pipeline now stores findings per episode; once more replays are synced, this card will show recurring takeaways automatically.', 180))}</p>"
            f"<div class='lesson-meta'>"
            f"<span class='pill'>Recurring threat: {esc(recurring_threat[0] if recurring_threat else 'Not enough loss replays')}</span>"
            f"<span class='pill'>Recurring strength: {esc(recurring_strength[0] if recurring_strength else 'No win pattern yet')}</span>"
            f"<span class='pill'>{esc(finding_source_label(latest[5] if latest else None))}</span>"
            f"</div>"
            f"{sparkline_html(parse_json_list(daily_gap_json), accent)}"
            f"</article>"
        )
    return "<section class='insight-grid'>" + "".join(cards) + "</section>"


def kaggle_findings_ledger(db):
    if not table_exists(db, "kaggle_episode_findings"):
        return "<div class='empty'>Game findings ledger appears after the next sync.</div>"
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
        ORDER BY e.created_at DESC LIMIT 20
        """
    ).fetchall()
    if not rows:
        return "<div class='empty'>No stored findings yet.</div>"
    body = []
    for label, created_at, opponent, result, delta, title, summary, our_style, opponent_style, swing_day, swing_value, status in rows:
        badge_class, badge_label = outcome_badge(result, delta or 0)
        matchup = f"{our_style or '—'} vs {opponent_style or '—'}"
        swing = (
            f"Day {swing_day} · {swing_value:+,.0f}"
            if swing_day is not None and swing_value is not None
            else "—"
        )
        body.append(
            f"<tr><td><b>{esc(label)}</b><br><span class='muted'>{fmt_timestamp(created_at)}</span></td>"
            f"<td>{esc(opponent or 'Unknown opponent')}</td>"
            f"<td>{esc(matchup)}</td>"
            f"<td><b>{esc(title or 'Stored finding')}</b><br><span class='muted ledger-summary'>{esc(truncate_text(summary, 120))}</span></td>"
            f"<td>{esc(swing)}</td>"
            f"<td><span class='badge {badge_class}'>{badge_label}</span><br><span class='source-note'>{esc(finding_source_label(status))}</span></td></tr>"
        )
    return (
        "<div class='table-wrap'><table><tr><th>Submission</th><th>Opponent</th><th>Opening Matchup</th>"
        "<th>Finding</th><th>Swing</th><th>Outcome</th></tr>"
        + "".join(body) + "</table></div>"
    )


def kaggle_finding_cards(db):
    if not table_exists(db, "kaggle_episode_findings"):
        return "<div class='empty'>Replay-backed film notes appear after findings are stored.</div>"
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
        ORDER BY e.created_at DESC LIMIT 6
        """
    ).fetchall()
    if not rows:
        return "<div class='empty'>No film notes stored yet.</div>"
    accents = ["forest", "clay", "gold"]
    cards = []
    for index, row in enumerate(rows):
        label, description, opponent, created_at, delta, result, status, title, summary, our_style, opponent_style, our_sig_json, opp_sig_json, daily_gap_json, peak_gap, trough_gap, swing_day, swing_value, lesson_1, lesson_2, lesson_3 = row
        badge_class, badge_label = outcome_badge(result, delta or 0)
        lessons = [lesson for lesson in (lesson_1, lesson_2, lesson_3) if lesson]
        lessons_html = "".join(f"<li>{esc(lesson)}</li>" for lesson in lessons) or "<li>No extra notes were stored for this game yet.</li>"
        accent = accents[index % len(accents)]
        cards.append(
            f"<article class='lesson-card'>"
            f"<div class='card-head'><div><h2>{esc(label)} vs {esc(opponent or 'Unknown opponent')}</h2>"
            f"<p>{esc(description or 'No submission note recorded.')} · {fmt_timestamp(created_at)}</p></div>"
            f"<span class='badge {badge_class}'>{badge_label}</span></div>"
            f"<p><b>{esc(title or 'Stored finding')}</b></p>"
            f"<p class='ledger-summary'>{esc(summary or 'No summary stored.')}</p>"
            f"<div class='lesson-meta'><span class='pill'>Our opener: {esc(our_style or 'Unknown')}</span>"
            f"<span class='pill'>Their opener: {esc(opponent_style or 'Unknown')}</span>"
            f"<span class='pill'>{esc(finding_source_label(status))}</span></div>"
            f"<div class='lesson-statline'>"
            f"<div class='metric-box'><small>Best gap</small><b>{'—' if peak_gap is None else f'{peak_gap:+,.0f}'}</b></div>"
            f"<div class='metric-box'><small>Worst gap</small><b>{'—' if trough_gap is None else f'{trough_gap:+,.0f}'}</b></div>"
            f"<div class='metric-box'><small>Largest swing</small><b>{'—' if swing_day is None or swing_value is None else f'D{int(swing_day)} {swing_value:+,.0f}'}</b></div>"
            f"</div>"
            f"<p><b>Our early sequence</b><br>{esc(' -> '.join(parse_json_list(our_sig_json)) or 'No stored signature')}</p>"
            f"<p><b>Their early sequence</b><br>{esc(' -> '.join(parse_json_list(opp_sig_json)) or 'No stored signature')}</p>"
            f"{sparkline_html(parse_json_list(daily_gap_json), accent)}"
            f"<ul class='lesson-list'>{lessons_html}</ul>"
            f"</article>"
        )
    return "<section class='lesson-grid'>" + "".join(cards) + "</section>"


def kaggle_opening_books(db):
    tracked = tracked_kaggle_submissions(db)
    if not tracked:
        return ""
    cards = []
    for submission in tracked:
        episode = db.execute(
            "SELECT id,opponent_team_name,result,reward_delta,created_at FROM kaggle_episodes "
            "WHERE submission_id=? AND replay_path IS NOT NULL ORDER BY created_at DESC LIMIT 1",
            (submission["id"],),
        ).fetchone()
        if episode is None:
            cards.append(
                f"<article class='opening-card'><div class='card-head'><div><h2>{esc(submission['label'])} Opening Book</h2>"
                f"<p>No replay has been downloaded for this submission yet.</p></div></div>"
                "<div class='empty'>Increase <code>--artifact-episodes</code> when syncing to materialize more replays.</div></article>"
            )
            continue
        episode_id, opponent, result, delta, created_at = episode
        steps = db.execute(
            "SELECT step_index,our_farmer_action,our_market_action,our_hands_action,"
            "opponent_farmer_action,opponent_market_action,opponent_hands_action "
            "FROM kaggle_episode_steps WHERE episode_id=? AND step_index BETWEEN 1 AND 12 ORDER BY step_index",
            (episode_id,),
        ).fetchall()
        badge_class, badge_label = outcome_badge(result, delta or 0)
        rows = "".join(
            f"<tr><td>T{step}</td><td>{esc(move_summary(our_farmer, our_market, our_hands))}</td>"
            f"<td>{esc(move_summary(opp_farmer, opp_market, opp_hands))}</td></tr>"
            for step, our_farmer, our_market, our_hands, opp_farmer, opp_market, opp_hands in steps
        ) or "<tr><td colspan='3'>Replay downloaded, but no steps were parsed.</td></tr>"
        cards.append(
            f"<article class='opening-card'><div class='card-head'><div><h2>{esc(submission['label'])} Opening Book</h2>"
            f"<p>Latest replay vs {esc(opponent or 'unknown opponent')} on {fmt_timestamp(created_at)}.</p></div>"
            f"<span class='badge {badge_class}'>{badge_label}</span></div>"
            f"<div class='table-wrap'><table class='step-table'><tr><th>Turn</th><th>Us</th><th>Them</th></tr>{rows}</table></div></article>"
        )
    return "<section class='opening-grid'>" + "".join(cards) + "</section>"


def opening_style(actions):
    text = " | ".join(part.upper() for part in actions if part)
    if "BUY_SEED MELON" in text or "PLANT MELON" in text:
        return "Melon rush"
    if "BUY_ANIMAL GOOSE" in text or "PLACE GOOSE" in text or "BUILD_COOP" in text:
        if "PLANT WHEAT" in text or "BUY_SEED WHEAT" in text or "BUY_PRODUCT WHEAT" in text:
            return "Goose + crop opener"
        return "Goose opener"
    if "BUILD_PASTURE" in text or "BUY_ANIMAL COW" in text or "BUY_ANIMAL SHEEP" in text:
        if text.count("HIRE") >= 3:
            return "Multi-worker pasture opener"
        return "Pasture livestock opener"
    if "PLANT STRAWBERRY" in text or "BUY_SEED STRAWBERRY" in text:
        return "Strawberry opener"
    if "PLANT WHEAT" in text or "BUY_SEED WHEAT" in text:
        return "Wheat crop opener"
    return "Mixed opener"


def opening_signature(actions, limit=4):
    signature = []
    for action in actions:
        if not action or action == "PASS" or action in signature:
            continue
        signature.append(action)
        if len(signature) >= limit:
            break
    return signature


def loss_lesson_lines(our_style, opponent_style, first_trailing_day, biggest_swing_day, biggest_swing_value):
    lines = []
    if "Pasture" in our_style and opponent_style != "Pasture livestock opener":
        lines.append("We invested in livestock infrastructure before first income while the opponent started a faster cash engine.")
    if first_trailing_day is not None and first_trailing_day <= 1:
        lines.append(f"We were already trailing in cash by day {first_trailing_day}, so the opening never established tempo.")
    elif biggest_swing_day is not None and biggest_swing_value <= -4000:
        lines.append(f"The decisive swing hit on day {biggest_swing_day}, when the cash gap moved {biggest_swing_value:+,.0f}.")
    if opponent_style == "Melon rush":
        lines.append("This replay lines up with a melon payout spike, which means we did not punish a greedy crop line early enough.")
    if opponent_style == "Goose + crop opener":
        lines.append("The goose-plus-crop line compounded sooner than our animal loop, so we were racing a faster early economy.")
    return lines[:3] or ["This one looks like a gradual efficiency loss rather than a single tactical blunder."]


def kaggle_loss_reviews(db):
    rows = db.execute(
        """
        SELECT e.id,COALESCE(t.label,'Submission ' || e.submission_id),s.description,e.opponent_team_name,
               e.created_at,e.reward_delta,e.result
        FROM kaggle_episodes e
        JOIN kaggle_submissions s ON s.id=e.submission_id
        LEFT JOIN kaggle_submission_tags t ON t.submission_id=e.submission_id
        WHERE COALESCE(t.is_tracked,0)=1 AND e.result='loss' AND e.replay_path IS NOT NULL
        ORDER BY e.created_at DESC LIMIT 6
        """
    ).fetchall()
    if not rows:
        return "<div class='empty'>Loss reviews appear after syncing at least one replay-backed defeat.</div>"

    cards = []
    shared_patterns = Counter()
    for episode_id, label, description, opponent, created_at, delta, result in rows:
        steps = db.execute(
            """
            SELECT step_index,day,our_farmer_action,our_market_action,opponent_farmer_action,
                   opponent_market_action,our_money,opponent_money
            FROM kaggle_episode_steps
            WHERE episode_id=? ORDER BY step_index
            """,
            (episode_id,),
        ).fetchall()
        opening_window = [row for row in steps if 1 <= row[0] <= 24]
        our_actions = []
        opponent_actions = []
        for _step, _day, our_farmer, our_market, opp_farmer, opp_market, _our_money, _opp_money in opening_window:
            if our_farmer and our_farmer != "PASS":
                our_actions.append(our_farmer)
            if our_market:
                our_actions.extend(part.strip() for part in our_market.split("|") if part.strip())
            if opp_farmer and opp_farmer != "PASS":
                opponent_actions.append(opp_farmer)
            if opp_market:
                opponent_actions.extend(part.strip() for part in opp_market.split("|") if part.strip())

        our_style = opening_style(our_actions)
        opponent_style = opening_style(opponent_actions)
        shared_patterns[(our_style, opponent_style)] += 1

        day_rows = db.execute(
            """
            SELECT day,MAX(our_money),MAX(opponent_money)
            FROM kaggle_episode_steps
            WHERE episode_id=?
            GROUP BY day ORDER BY day
            """,
            (episode_id,),
        ).fetchall()
        gaps = [(day, (our_money or 0) - (opponent_money or 0)) for day, our_money, opponent_money in day_rows]
        first_trailing_day = next((day for day, gap in gaps if gap < 0), None)
        peak_day, peak_gap = max(gaps, key=lambda item: item[1]) if gaps else (None, 0)
        trough_day, trough_gap = min(gaps, key=lambda item: item[1]) if gaps else (None, 0)
        biggest_swing_day, biggest_swing_value = None, 0
        for (prev_day, prev_gap), (day, gap) in zip(gaps, gaps[1:]):
            swing = gap - prev_gap
            if biggest_swing_day is None or swing < biggest_swing_value:
                biggest_swing_day, biggest_swing_value = day, swing

        lessons = "".join(f"<li>{esc(line)}</li>" for line in loss_lesson_lines(
            our_style, opponent_style, first_trailing_day, biggest_swing_day, biggest_swing_value
        ))
        cards.append(
            f"<article class='lesson-card'>"
            f"<div class='card-head'><div><h2>{esc(label)} vs {esc(opponent or 'Unknown opponent')}</h2>"
            f"<p>{esc(description or 'No submission note recorded.')} · {fmt_timestamp(created_at)}</p></div>"
            f"<span class='badge rejected'>Loss {delta:+,.0f}</span></div>"
            f"<div class='lesson-meta'><span class='pill'>Our opener: {esc(our_style)}</span>"
            f"<span class='pill'>Their opener: {esc(opponent_style)}</span></div>"
            f"<div class='lesson-statline'>"
            f"<div class='metric-box'><small>Best cash edge</small><b>{peak_gap:+,.0f}</b></div>"
            f"<div class='metric-box'><small>Worst cash hole</small><b>{trough_gap:+,.0f}</b></div>"
            f"<div class='metric-box'><small>Biggest swing day</small><b>{'Day ' + str(biggest_swing_day) if biggest_swing_day is not None else '—'}</b></div>"
            f"</div>"
            f"<p><b>Our early sequence</b><br>{esc(' -> '.join(opening_signature(our_actions)) or 'No early action signature')}</p>"
            f"<p><b>Their early sequence</b><br>{esc(' -> '.join(opening_signature(opponent_actions)) or 'No early action signature')}</p>"
            f"<ul class='lesson-list'>{lessons}</ul>"
            f"</article>"
        )

    common = ""
    if shared_patterns:
        (our_style, opponent_style), count = shared_patterns.most_common(1)[0]
        common = (
            f"<div class='callout'>Most common synced loss pattern so far: "
            f"<b>{esc(our_style)}</b> into <b>{esc(opponent_style)}</b> "
            f"({count} replay{'s' if count != 1 else ''}).</div>"
        )
    return common + "<section class='lesson-grid'>" + "".join(cards) + "</section>"


def kaggle_hero(db):
    submissions = tracked_kaggle_submissions(db)
    if not submissions:
        return ""
    sync = latest_kaggle_sync(db)
    replay_count = db.execute(
        "SELECT COUNT(*) FROM kaggle_episodes WHERE replay_path IS NOT NULL"
    ).fetchone()[0] if table_exists(db, "kaggle_episodes") else 0
    leader = max(
        submissions,
        key=lambda item: (parse_score(item["public_score"]) is not None, parse_score(item["public_score"]) or float("-inf")),
    )
    freshest = max(submissions, key=lambda item: item["submitted_at"] or "")
    hero_copy = (
        f"{leader['label']} currently holds the strongest synced public score, while {freshest['label']} is "
        f"the newest tracked build from {fmt_timestamp(freshest['submitted_at'])}."
    )
    if sync:
        sync_copy = (
            f"{sync[2]} submissions, {sync[3]} episodes, and {sync[4]} replay files were pulled on "
            f"{fmt_timestamp(sync[1] or sync[0])}."
        )
    else:
        sync_copy = "Live Kaggle sync data will appear here after the first import."
    return (
        "<section class='hero kaggle-hero'>"
        "<div><span class='section-kicker'>Live Kaggle Match Desk</span>"
        f"<h2>{esc(hero_copy)}</h2>"
        "<p>This layer is about what happened in the public arena: which submission is live, who it faced, and how the first turns actually unfolded against opponents.</p></div>"
        f"<div class='hero-note'><b>Sync Snapshot</b><div class='progress'><div style='width:{min(100, 20 + replay_count * 12):.1f}%'></div></div>"
        f"<p>{esc(sync_copy)}</p><p>{replay_count} replay artefact(s) currently parsed into step-by-step action rows.</p></div></section>"
    )


def kaggle_sections(db):
    if not has_kaggle_data(db):
        return ""
    return (
        kaggle_submission_strip(db)
        + "<section class='grid'>"
        + "<article class='card span-7'><div class='card-head'><div><h2>Recent Kaggle Matchups</h2><p>Public episodes for the tracked submissions, with results and replay coverage.</p></div></div>"
        + kaggle_recent_matchups(db) + "</article>"
        + "<article class='card span-5'><div class='card-head'><div><h2>Move Fingerprints</h2><p>The first three in-game days reveal what each submission actually prefers to do, not just what its description claims.</p></div></div>"
        + kaggle_action_fingerprints(db) + "</article>"
        + "<article class='card span-12'><div class='card-head'><div><h2>Submission Intel</h2><p>Stored findings rolled up by tracked submission, so each build has a stable film-room summary instead of a one-off loss note.</p></div></div>"
        + kaggle_submission_intel(db) + "</article>"
        + "<article class='card span-12'><div class='card-head'><div><h2>Findings Ledger</h2><p>One stored finding row per synced game, covering both tracked submissions whether the episode has replay-backed analysis or only outcome metadata.</p></div></div>"
        + kaggle_findings_ledger(db) + "</article>"
        + "<article class='card span-12'><div class='card-head'><div><h2>Film Notes</h2><p>Latest game-by-game notes with opener matchup, gap curve, and stored lessons pulled from the database.</p></div></div>"
        + kaggle_finding_cards(db) + "</article>"
        + "<article class='card span-12'><div class='card-head'><div><h2>Opening Books</h2><p>The first 12 turns from the latest replay for each tracked submission, shown directly against the opponent's opening.</p></div></div>"
        + kaggle_opening_books(db) + "</article>"
        + "</section>"
    )


def discovery_dashboard(db):
    """Live campaign cards, with a clear fallback for pre-telemetry runs."""
    if not table_exists(db, "promotion_trials"):
        return """
<article class='card span-12'><div class='card-head'><div><h2>Automated challenger campaign</h2>
<p>No champion–challenger campaign has been started in this database.</p></div></div>
<div class='empty'>Run <code>tools/run_champion_challenger.py</code> to generate and evaluate strategy mutations.</div></article>"""

    campaign = None
    if table_exists(db, "discovery_campaigns"):
        campaign = db.execute(
            "SELECT id,challenger_count,seeds_per_challenger,total_games,completed_games,"
            "completed_challengers,status,current_challenger,current_genome_id,current_seed,current_side,"
            "started_at,updated_at FROM discovery_campaigns ORDER BY id DESC LIMIT 1"
        ).fetchone()

    if campaign:
        (campaign_id, challengers, seeds, total_games, completed_games, completed_challengers,
         status, current_number, current_genome, current_seed, current_side, started_at, updated_at) = campaign
        current_title = None
        if current_genome:
            row = db.execute(
                "SELECT e.title FROM promotion_trials p JOIN experiments e ON e.id=p.experiment_id "
                "WHERE p.genome_id=? ORDER BY p.id DESC LIMIT 1", (current_genome,)
            ).fetchone()
            current_title = row[0] if row else current_genome
        percent = 100*completed_games/max(1,total_games)
        if status == "running" and current_number:
            current_message = (
                f"Challenger {current_number}/{challengers}: {friendly_strategy(current_title)} · "
                f"seed {current_seed} · challenger playing as Player {(current_side or 0)+1}"
                if current_seed is not None and current_side is not None
                else f"Preparing challenger {current_number}/{challengers}: {friendly_strategy(current_title)}"
            )
        else:
            current_message = "Campaign complete." if status == "completed" else status.title()
        campaign_status_class = "testing" if status == "running" else "accepted"
        summary = f"""
<article class='card span-12'><div class='card-head'><div><h2>Live automated discovery</h2>
<p>Every challenger game is saved immediately. This is the structured version of the terminal log.</p></div>
<span class='badge {campaign_status_class}'>{esc(status.title())}</span></div>
<div class='kpis' style='margin:10px 0 14px'>
<div class='kpi'><div class='kpi-label'>Campaign</div><div class='kpi-value'>#{campaign_id}</div><div class='kpi-detail'>Started {esc(started_at)}</div></div>
<div class='kpi'><div class='kpi-label'>Challengers finished</div><div class='kpi-value'>{completed_challengers}/{challengers}</div><div class='kpi-detail'>{challengers-completed_challengers} remaining</div></div>
<div class='kpi'><div class='kpi-label'>Games completed</div><div class='kpi-value'>{completed_games:,}/{total_games:,}</div><div class='kpi-detail'>{percent:.1f}% complete</div></div>
<div class='kpi'><div class='kpi-label'>Seeds per challenger</div><div class='kpi-value'>{seeds}</div><div class='kpi-detail'>{seeds*2} side-swapped games each</div></div>
<div class='kpi'><div class='kpi-label'>Last database update</div><div class='kpi-value' style='font-size:16px'>{esc(updated_at)}</div><div class='kpi-detail'>Dashboard refreshes every 10 seconds</div></div>
</div><div class='message info'><strong>Now running</strong>{esc(current_message)}</div>
<div class='progress'><div style='width:{percent:.2f}%'></div></div></article>"""
        campaign_filter = "WHERE p.campaign_id=?" if column_exists(db,"promotion_trials","campaign_id") else ""
        params = (campaign_id,) if campaign_filter else ()
    else:
        trial_count = db.execute("SELECT COUNT(*) FROM promotion_trials").fetchone()[0]
        stored_games = db.execute("SELECT COUNT(*) FROM trial_games").fetchone()[0] if table_exists(db,"trial_games") else 0
        summary = f"""
<article class='card span-12'><div class='card-head'><div><h2>Automated discovery — legacy run in progress</h2>
<p>This campaign started before per-game live telemetry was added.</p></div><span class='badge testing'>Running externally</span></div>
<div class='messages'><div class='message info'><strong>Stored so far</strong>{trial_count} challengers and {stored_games:,} games have been committed.</div>
<div class='message warn'><strong>Current game unavailable</strong>The old process stores results only after all 40 games for a challenger finish.</div>
<div class='message good'><strong>Future runs are fully live</strong>New campaigns show challenger number, seed, player side, timestamp, score, and outcome after every game.</div></div></article>"""
        campaign_filter, params = "", ()

    trials = db.execute(
        "SELECT e.title,p.seed_count,p.wins,p.ties,p.losses,p.mean_delta,p.lower_confidence_bound,p.promoted,p.created_at "
        "FROM promotion_trials p JOIN experiments e ON e.id=p.experiment_id "
        f"{campaign_filter} ORDER BY p.id DESC LIMIT 12", params,
    ).fetchall()
    trial_rows = "".join(
        f"<tr><td><b>{esc(friendly_strategy(title))}</b><br><span class='muted'>{esc(title)}</span></td>"
        f"<td>{seeds}</td><td>{wins}W / {ties}T / {losses}L</td>"
        f"<td class='{delta_class(delta)}'>{delta:+,.1f}</td>"
        f"<td>{'Pending' if bound is None else f'{bound:+,.1f}'}</td>"
        f"<td><span class='badge {trial_decision(promoted,bound)[0]}'>{trial_decision(promoted,bound)[1]}</span></td>"
        f"<td>{esc(created)}</td></tr>"
        for title,seeds,wins,ties,losses,delta,bound,promoted,created in trials
    ) or "<tr><td colspan='7'>The first challenger is still running.</td></tr>"

    if table_exists(db,"trial_games"):
        has_timestamp = column_exists(db,"trial_games","completed_at")
        has_campaign = column_exists(db,"trial_games","campaign_id") and campaign
        time_expr = "g.completed_at" if has_timestamp else "'Recorded before timestamps'"
        game_filter = "WHERE g.campaign_id=?" if has_campaign else ""
        game_params = (campaign[0],) if has_campaign else ()
        games = db.execute(
            f"SELECT {time_expr},e.title,g.seed,g.challenger_player,g.champion_score,g.challenger_score,g.delta "
            "FROM trial_games g JOIN promotion_trials p ON p.id=g.trial_id "
            "JOIN experiments e ON e.id=p.experiment_id "
            f"{game_filter} ORDER BY g.rowid DESC LIMIT 20", game_params,
        ).fetchall()
    else:
        games=[]
    game_rows="".join(
        f"<tr><td>{esc(when or 'Just now')}</td><td><b>{esc(friendly_strategy(title))}</b></td><td>{seed}</td>"
        f"<td>Player {side+1}</td><td>${challenger_score:,.0f}</td><td>${champion_score:,.0f}</td>"
        f"<td><span class='badge {game_outcome(delta)[0]}'>{game_outcome(delta)[1]} {delta:+,.0f}</span></td></tr>"
        for when,title,seed,side,champion_score,challenger_score,delta in games
    ) or "<tr><td colspan='7'>No individual games stored yet.</td></tr>"

    events_html=""
    if campaign and table_exists(db,"discovery_events"):
        events=db.execute(
            "SELECT occurred_at,event_type,message FROM discovery_events WHERE campaign_id=? ORDER BY id DESC LIMIT 20",
            (campaign[0],),
        ).fetchall()
        event_rows="".join(
            f"<tr><td>{esc(when)}</td><td><span class='badge info'>{esc(kind.replace('_',' ').title())}</span></td><td style='text-align:left'>{esc(message)}</td></tr>"
            for when,kind,message in events
        )
        events_html=f"""<article class='card span-12'><div class='card-head'><div><h2>Live activity messages</h2><p>The same meaningful events printed in the terminal, stored permanently.</p></div></div><table><tr><th>Timestamp</th><th>Event</th><th>Message</th></tr>{event_rows}</table></article>"""

    return summary+f"""
<article class='card span-12'><div class='card-head'><div><h2>Challenger outcomes</h2><p>One row per completed or active challenger. Positive mean delta favors the challenger.</p></div></div>
<table><tr><th>Challenger</th><th>Seeds</th><th>Paired record</th><th>Mean money delta</th><th>Confidence lower bound</th><th>Decision</th><th>Started</th></tr>{trial_rows}</table></article>
<article class='card span-12'><div class='card-head'><div><h2>Latest challenger games</h2><p>Newest first. Each seed appears twice because player positions are swapped.</p></div></div>
<table><tr><th>Completed</th><th>Challenger</th><th>Seed</th><th>Challenger side</th><th>Challenger money</th><th>Champion money</th><th>Outcome</th></tr>{game_rows}</table></article>"""+events_html


def generate_dashboard(db_path, output, run_id=None):
    """Regenerate the dashboard snapshot; safe during a running league."""
    db_path, output = Path(db_path), Path(output)
    db = sqlite3.connect(db_path, timeout=30)
    db.execute("PRAGMA busy_timeout = 30000")
    kaggle_present = has_kaggle_data(db)
    if run_id is None:
        row = db.execute("SELECT MAX(id) FROM runs").fetchone() if table_exists(db, "runs") else None
        run_id = row[0] if row and row[0] is not None else None
    generated_at = datetime.now().astimezone().strftime("%b %d, %Y · %I:%M:%S %p %Z")
    if run_id is None:
        if kaggle_present:
            discovery_html = discovery_dashboard(db) if table_exists(db, "promotion_trials") else ""
            document = f"""<!doctype html><html><head><meta charset='utf-8'><meta http-equiv='refresh' content='10'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Kaggriculture Match Desk</title><style>{STYLE}</style></head><body><main class='shell'>
<header class='topbar'><div><h1>Kaggriculture Match Desk</h1><p class='muted'>Tracked Kaggle submissions, recent public episodes, and replay-level move comparisons.</p></div><div class='meta'><span class='pill'><span class='dot'></span>Auto-updating</span><span class='pill'>{esc(generated_at)}</span></div></header>
{kaggle_hero(db)}
{kaggle_sections(db)}
{"<section class='grid'>" + discovery_html + "</section>" if discovery_html else ""}
</main></body></html>"""
        else:
            document = f"""<!doctype html><html><head><meta charset='utf-8'><meta http-equiv='refresh' content='10'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Kaggriculture Discovery</title><style>{STYLE}</style></head><body><main class='shell'>
<header class='topbar'><div><h1>Kaggriculture Strategy Discovery</h1><p class='muted'>Live champion–challenger games, outcomes, and promotion decisions.</p></div><div class='meta'><span class='pill'><span class='dot'></span>Auto-updating</span><span class='pill'>{esc(generated_at)}</span></div></header>
<section class='grid'>{discovery_dashboard(db)}</section></main></body></html>"""
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(document)
        return output.resolve()
    versions = versions_for_run(db, run_id)
    seed_count = db.execute("SELECT seed_count FROM runs WHERE id=?", (run_id,)).fetchone()[0]
    completed = db.execute("SELECT COUNT(*) FROM games WHERE run_id=?", (run_id,)).fetchone()[0]
    expected = seed_count * len(versions) * (len(versions) - 1)
    progress = 100 * completed / max(1, expected)
    ratings = bradley_terry(db, run_id, versions)
    stats = planner_stats(db, run_id)
    counts = win_counts(db, run_id, versions)
    champion = max(ratings, key=ratings.get)
    runner_up = max((v for v in versions if v != champion), key=lambda v: ratings[v], default=champion)
    champ_stats = stats.get(champion, {"money": 0, "max_runtime": 0, "animals": 0, "workers": 0})
    other_stats = stats.get(runner_up, {"money": 0})
    money_edge = champ_stats["money"] - other_stats["money"]
    champ_games = counts[champion]["games"]
    win_rate = counts[champion]["wins"] / max(1, champ_games)
    max_runtime = max((value["max_runtime"] for value in stats.values()), default=0)
    headroom = max(0, 1000 - max_runtime)
    top_candidate = db.execute(
        "SELECT chosen_strategy,COUNT(*) n FROM decisions JOIN games ON games.id=game_id "
        "WHERE run_id=? GROUP BY chosen_strategy ORDER BY n DESC LIMIT 1",
        (run_id,),
    ).fetchone()
    top_name = friendly_strategy(top_candidate[0]) if top_candidate else "No decision yet"
    top_share = (
        top_candidate[1]
        / max(
            1,
            db.execute(
                "SELECT COUNT(*) FROM decisions JOIN games ON games.id=game_id WHERE run_id=?",
                (run_id,),
            ).fetchone()[0],
        )
        if top_candidate
        else 0
    )
    confidence = "Early signal" if seed_count < 10 else ("Useful evidence" if seed_count < 50 else "Strong evidence")
    verdict = (
        f"{champion.upper()} is leading this run. It won {counts[champion]['wins']} of {champ_games} games and "
        f"earned ${money_edge:,.0f} more per game than {runner_up.upper()} on average."
    ) if completed else "The league is starting. Results will appear after the first completed game."
    sample_message = (
        f"Only {seed_count} paired seed{' is' if seed_count==1 else 's are'} included. Treat this as a smoke test, not proof. Run 20–100 seeds before promoting a planner."
        if seed_count < 20 else f"This run includes {seed_count} paired seeds, enough for a more stable comparison."
    )
    runtime_message = (
        f"Slowest planning decision was {max_runtime:.0f} ms, leaving {headroom:.0f} ms before Kaggle's 1,000 ms limit."
        if max_runtime < 1000 else f"Warning: planning reached {max_runtime:.0f} ms and exceeded Kaggle's 1,000 ms limit."
    )
    ratings_rows = "".join(
        f"<tr><td><b>{esc(name.upper())}</b>{' <span class=\"badge accepted\">Leader</span>' if name==champion else ''}</td>"
        f"<td>{ratings[name]:.1f}</td><td>{counts[name]['wins']}/{counts[name]['games']}</td><td>${stats.get(name,{}).get('money',0):,.0f}</td></tr>"
        for name in sorted(versions, key=lambda v: ratings[v], reverse=True)
    )
    discovery_html = discovery_dashboard(db) if table_exists(db, "promotion_trials") else ""
    document = f"""<!doctype html><html><head><meta charset='utf-8'><meta http-equiv='refresh' content='10'><meta name='viewport' content='width=device-width,initial-scale=1'><title>Kaggriculture Strategy Desk</title><style>{STYLE}</style></head><body><main class='shell'>
<header class='topbar'><div><h1>Kaggriculture Strategy Desk</h1><p class='muted'>Public Kaggle telemetry up front, local research evidence underneath, and enough context to decide what to run next.</p></div><div class='meta'><span class='pill'><span class='dot'></span>Auto-updating</span><span class='pill'>Run {run_id}</span><span class='pill'>{esc(generated_at)}</span></div></header>
{kaggle_hero(db) if kaggle_present else ""}
{kaggle_sections(db) if kaggle_present else ""}
<section class='hero local-hero'><div><span class='section-kicker'>Local Research League</span><h2>{esc(verdict)}</h2><p>The local ladder is where we decide if a strategic change is real before trusting it on Kaggle. Ratings, money deltas, paired wins, and runtime headroom below are the proof layer.</p></div><div class='hero-note'><b>League progress</b><div class='progress'><div style='width:{progress:.1f}%'></div></div><p>{completed} of {expected} games complete · {progress:.0f}% finished</p></div></section>
<section class='kpis'>
<div class='kpi'><div class='kpi-label'>Current leader</div><div class='kpi-value'>{esc(champion.upper())}</div><div class='kpi-detail'>Bradley–Terry rating {ratings[champion]:.1f}</div></div>
<div class='kpi'><div class='kpi-label'>Paired win rate</div><div class='kpi-value'>{win_rate:.0%}</div><div class='kpi-detail'>{counts[champion]['wins']} wins in {champ_games} games</div></div>
<div class='kpi'><div class='kpi-label'>Average money edge</div><div class='kpi-value'>${money_edge:,.0f}</div><div class='kpi-detail'>{champion.upper()} versus {runner_up.upper()}</div></div>
<div class='kpi'><div class='kpi-label'>Runtime headroom</div><div class='kpi-value'>{headroom:.0f} ms</div><div class='kpi-detail'>Slowest decision: {max_runtime:.0f} ms</div></div>
<div class='kpi'><div class='kpi-label'>Most-used strategy</div><div class='kpi-value' style='font-size:18px'>{esc(top_name)}</div><div class='kpi-detail'>{top_share:.0%} of replans</div></div>
</section>
<section class='messages'><div class='message good'><strong>What is winning?</strong>{esc(verdict)}</div><div class='message warn'><strong>How much should I trust it?</strong>{esc(sample_message)}</div><div class='message info'><strong>Is it safe to submit?</strong>{esc(runtime_message)}</div></section>
<section class='grid'>
{discovery_html}
<article class='card span-5'><div class='card-head'><div><h2>Planner scoreboard</h2><p>Rating ranks planners; wins and money show the underlying evidence.</p></div></div><table><tr><th>Planner</th><th>Rating</th><th>Wins</th><th>Avg money</th></tr>{ratings_rows}</table><div class='callout'>A rating gap from one seed is preliminary. Paired games swap player positions to remove side bias.</div></article>
<article class='card span-7'><div class='card-head'><div><h2>Strategy choices</h2><p>How often the planners selected each operating policy during replanning.</p></div></div>{candidate_popularity(db,run_id)}<p class='help'>Frequent selection means rollout search repeatedly preferred that policy; it does not alone prove the policy caused every win.</p></article>
<article class='card span-6'><div class='card-head'><div><h2>Recent games</h2><p>Actual final money, with player order shown explicitly.</p></div></div><table><tr><th>Seed</th><th>Player 1</th><th>Player 2</th><th>Winner</th><th>Margin</th></tr>{recent_games(db,run_id)}</table></article>
<article class='card span-6'><div class='card-head'><div><h2>Head-to-head win matrix</h2><p>Read across: the percentage of games the row planner beat the column planner.</p></div></div><table>{win_matrix(db,run_id,versions)}</table><p class='help'>Each seed is played twice with positions reversed.</p></article>
<article class='card span-7'><div class='card-head'><div><h2>Hardest planning decisions</h2><p>The slowest replans, including the runner-up and rollout-value lead.</p></div></div><table><tr><th>When</th><th>Chosen</th><th>Runner-up</th><th>Lead</th><th>Time</th></tr>{decision_table(db,run_id)}</table><p class='help'>A small lead means the choice was close and may be sensitive to market conditions. A large lead indicates a confident rollout preference.</p></article>
<article class='card span-5'><div class='card-head'><div><h2>Planning runtime</h2><p>Distribution of replanning times. Every bar should remain below 1,000 ms.</p></div></div>{runtime_bars(db,run_id)}<div class='callout'>{esc(runtime_message)}</div></article>
<article class='card span-4'><div class='card-head'><div><h2>Rating history</h2><p>Tracks whether improvements persist across separate league runs.</p></div></div>{line_chart(rating_history(db))}</article>
<article class='card span-8'><div class='card-head'><div><h2>Experiment journal</h2><p>What changed, why it was tested, and what the evidence concluded.</p></div></div><table><tr><th>ID / Parent</th><th>Experiment and hypothesis</th><th>Status</th><th>Planner</th><th>Result message</th></tr>{experiments_table(db)}</table></article>
</section></main></body></html>"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(document)
    return output.resolve()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--db",type=Path,default=Path(".ladder/ladder.sqlite3"))
    parser.add_argument("--run-id",type=int)
    parser.add_argument("--output",type=Path,default=Path(".ladder/dashboard.html"))
    parser.add_argument("--watch",action="store_true",help="regenerate continuously while experiments run")
    parser.add_argument("--interval",type=float,default=10.0)
    args=parser.parse_args()
    if not args.watch:
        print(generate_dashboard(args.db,args.output,args.run_id))
        return
    print(f"Watching {args.db} and updating {args.output} every {args.interval:g} seconds. Press Ctrl+C to stop.")
    try:
        while True:
            try:
                path=generate_dashboard(args.db,args.output,args.run_id)
                print(f"[{datetime.now().astimezone().strftime('%H:%M:%S')}] updated {path}",flush=True)
            except sqlite3.OperationalError as exc:
                print(f"[{datetime.now().astimezone().strftime('%H:%M:%S')}] database busy; retrying: {exc}",flush=True)
            time.sleep(max(1,args.interval))
    except KeyboardInterrupt:
        print("Dashboard watcher stopped.")


if __name__=="__main__":
    main()
