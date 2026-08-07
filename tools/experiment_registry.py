"""Manage research experiments stored alongside local ladder results."""
import argparse
import sqlite3
from pathlib import Path

from run_local_ladder import SCHEMA


STATUSES = ("planned", "testing", "accepted", "rejected", "inconclusive")


def list_experiments(db):
    rows = db.execute(
        "SELECT id,title,status,parent_id,planner_version,hypothesis,notes "
        "FROM experiments ORDER BY id"
    ).fetchall()
    print("ID      status        planner  parent   title")
    for exp_id, title, status, parent, planner, _hypothesis, _notes in rows:
        print(f"{exp_id:7s} {status:13s} {(planner or '-'):8s} {(parent or '-'):8s} {title}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, default=Path(".ladder/ladder.sqlite3"))
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list")
    add = subparsers.add_parser("add")
    add.add_argument("id")
    add.add_argument("title")
    add.add_argument("--status", choices=STATUSES, default="planned")
    add.add_argument("--parent")
    add.add_argument("--planner")
    add.add_argument("--hypothesis", default="")
    add.add_argument("--notes", default="")

    update = subparsers.add_parser("update")
    update.add_argument("id")
    update.add_argument("--status", choices=STATUSES)
    update.add_argument("--notes")

    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(args.db)
    db.executescript(SCHEMA)

    if args.command == "add":
        db.execute(
            "INSERT INTO experiments(id,title,status,parent_id,planner_version,hypothesis,notes) "
            "VALUES(?,?,?,?,?,?,?)",
            (args.id, args.title, args.status, args.parent, args.planner,
             args.hypothesis, args.notes),
        )
        db.commit()
    elif args.command == "update":
        existing = db.execute("SELECT status,notes FROM experiments WHERE id=?", (args.id,)).fetchone()
        if existing is None:
            parser.error(f"unknown experiment {args.id!r}")
        status = args.status or existing[0]
        notes = args.notes if args.notes is not None else existing[1]
        decided_at = "CURRENT_TIMESTAMP" if status in ("accepted", "rejected", "inconclusive") else "NULL"
        db.execute(
            f"UPDATE experiments SET status=?,notes=?,decided_at={decided_at} WHERE id=?",
            (status, notes, args.id),
        )
        db.commit()

    list_experiments(db)


if __name__ == "__main__":
    main()
