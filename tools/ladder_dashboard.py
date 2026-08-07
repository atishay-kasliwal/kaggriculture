"""Generate a dependency-free HTML dashboard from the ladder database."""
import argparse
import html
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from run_local_ladder import bradley_terry


STYLE = """
body{font:14px system-ui;margin:32px;background:#f6f7f9;color:#18212b}
h1,h2{margin-bottom:8px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(380px,1fr));gap:18px}
.card{background:white;border:1px solid #dde2e7;border-radius:10px;padding:18px;box-shadow:0 2px 8px #0000000a}
table{border-collapse:collapse;width:100%}th,td{padding:7px;border-bottom:1px solid #e8ebee;text-align:right}
th:first-child,td:first-child{text-align:left}.bar{height:18px;background:#3978d4;border-radius:3px;color:white;padding-left:5px;min-width:2px}
.muted{color:#687482}.good{color:#157f3b;font-weight:600}svg{width:100%;height:230px}.axis{stroke:#aab2bb}.line{fill:none;stroke-width:3}
"""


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


def rating_history(db):
    histories = defaultdict(list)
    for (run_id, versions_json) in db.execute("SELECT id,versions_json FROM runs ORDER BY id"):
        versions = json.loads(versions_json)
        if len(versions) < 2:
            continue
        for planner, rating in bradley_terry(db, run_id, versions).items():
            histories[planner].append((run_id, rating))
    return histories


def line_chart(histories):
    colors = ["#3978d4", "#e16a3d", "#2a9d68", "#8f63c7", "#d39b20"]
    points = [point for values in histories.values() for point in values]
    if not points:
        return "<p class='muted'>No rating history yet.</p>"
    min_run, max_run = min(x for x, _ in points), max(x for x, _ in points)
    min_rating, max_rating = min(y for _, y in points), max(y for _, y in points)
    run_span = max(1, max_run - min_run)
    rating_span = max(1, max_rating - min_rating)
    paths = []
    legend = []
    for index, (planner, values) in enumerate(sorted(histories.items())):
        color = colors[index % len(colors)]
        coords = [
            (30 + 540 * (run - min_run) / run_span,
             205 - 175 * (rating - min_rating) / rating_span)
            for run, rating in values
        ]
        path = " ".join(("M" if i == 0 else "L") + f"{x:.1f},{y:.1f}" for i, (x, y) in enumerate(coords))
        paths.append(f"<path class='line' stroke='{color}' d='{path}'/>")
        legend.append(f"<span style='color:{color}'>●</span> {html.escape(planner)}")
    return (
        "<svg viewBox='0 0 600 230'><line class='axis' x1='30' y1='205' x2='575' y2='205'/>"
        "<line class='axis' x1='30' y1='20' x2='30' y2='205'/>" + "".join(paths) + "</svg>"
        + "<p>" + " &nbsp; ".join(legend) + "</p>"
    )


def candidate_popularity(db, run_id):
    rows = db.execute(
        "SELECT chosen_strategy,COUNT(*) FROM decisions JOIN games ON games.id=game_id "
        "WHERE run_id=? GROUP BY chosen_strategy ORDER BY COUNT(*) DESC", (run_id,)
    ).fetchall()
    total = sum(count for _, count in rows) or 1
    return "".join(
        f"<p>{html.escape(name)} — {count} ({count/total:.1%})"
        f"<div class='bar' style='width:{max(1, 90*count/total):.1f}%'>&nbsp;</div></p>"
        for name, count in rows
    )


def runtime_histogram(db, run_id):
    values = [row[0] for row in db.execute(
        "SELECT planning_time_ms FROM decisions JOIN games ON games.id=game_id "
        "WHERE run_id=? AND planning_time_ms IS NOT NULL", (run_id,)
    )]
    buckets = Counter(int(value // 50) * 50 for value in values)
    peak = max(buckets.values(), default=1)
    return "".join(
        f"<tr><td>{start}–{start+49} ms</td><td>{count}</td>"
        f"<td><div class='bar' style='width:{90*count/peak:.1f}%'>&nbsp;</div></td></tr>"
        for start, count in sorted(buckets.items())
    )


def win_matrix(db, run_id, versions):
    wins = Counter()
    games = Counter()
    for p0, p1, s0, s1 in db.execute(
        "SELECT player0,player1,score0,score1 FROM games WHERE run_id=?", (run_id,)
    ):
        games[p0, p1] += 1
        games[p1, p0] += 1
        if s0 > s1:
            wins[p0, p1] += 1
        elif s1 > s0:
            wins[p1, p0] += 1
        else:
            wins[p0, p1] += 0.5
            wins[p1, p0] += 0.5
    header = "<tr><th>Planner</th>" + "".join(f"<th>{html.escape(v)}</th>" for v in versions) + "</tr>"
    rows = []
    for left in versions:
        cells = []
        for right in versions:
            cells.append("—" if left == right else f"{wins[left,right]/max(1,games[left,right]):.1%}")
        rows.append(f"<tr><td>{html.escape(left)}</td>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")
    return header + "".join(rows)


def experiments_table(db):
    rows = db.execute(
        "SELECT id,title,status,planner_version,parent_id FROM experiments ORDER BY id"
    ).fetchall()
    return "".join(
        f"<tr><td>{html.escape(exp_id)}</td><td>{html.escape(title)}</td>"
        f"<td>{html.escape(status)}</td><td>{html.escape(planner or '—')}</td>"
        f"<td>{html.escape(parent or '—')}</td></tr>"
        for exp_id, title, status, planner, parent in rows
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path(".ladder/ladder.sqlite3"))
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--output", type=Path, default=Path(".ladder/dashboard.html"))
    args = parser.parse_args()
    db = sqlite3.connect(args.db)
    run_id = args.run_id or latest_run(db)
    versions = versions_for_run(db, run_id)
    ratings = bradley_terry(db, run_id, versions)
    rating_rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td class='good'>{rating:.1f}</td></tr>"
        for name, rating in sorted(ratings.items(), key=lambda item: item[1], reverse=True)
    )
    document = f"""<!doctype html><meta charset='utf-8'><title>Kaggriculture League</title>
<style>{STYLE}</style><h1>Kaggriculture Research League</h1><p class='muted'>Run {run_id}</p>
<div class='grid'>
<section class='card'><h2>Bradley–Terry ratings</h2><table><tr><th>Planner</th><th>Rating</th></tr>{rating_rows}</table></section>
<section class='card'><h2>Win matrix</h2><table>{win_matrix(db, run_id, versions)}</table></section>
<section class='card'><h2>Candidate popularity</h2>{candidate_popularity(db, run_id)}</section>
<section class='card'><h2>Planning runtime histogram</h2><table>{runtime_histogram(db, run_id)}</table></section>
<section class='card'><h2>Rating history</h2>{line_chart(rating_history(db))}</section>
<section class='card'><h2>Experiment registry</h2><table><tr><th>ID</th><th>Title</th><th>Status</th><th>Planner</th><th>Parent</th></tr>{experiments_table(db)}</table></section>
</div>"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(document)
    print(args.output.resolve())


if __name__ == "__main__":
    main()
