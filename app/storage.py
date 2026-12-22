"""One immutable report per run. Later reviews are append-only, in event order."""

import sqlite3
from contextlib import closing, contextmanager

from .rules import VERSION
from .schemas import Problem, Recent, Report, Review


def missing():
    return Problem(
        "missing", "Comparison not found.", "id", "Open another report from History.", 404
    )


class Store:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def session(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA secure_delete=ON")
            yield conn

    def init(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.session() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise RuntimeError("Unknown database schema. Use a new CLAUSE_DB path.")
            db.executescript("""
            BEGIN;
            CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, recent TEXT NOT NULL, snapshot TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reviews(report TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE, event TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS by_report ON reviews(report);
            PRAGMA user_version=1;
            COMMIT;
            """)

    def save(self, report):
        recent = Recent.model_validate(report.model_dump())
        with self.session() as db:
            db.execute(
                "INSERT INTO reports VALUES(?,?,?)",
                (report.id, recent.model_dump_json(), report.model_dump_json()),
            )

    def recent(self, limit):
        with self.session() as db:
            return [
                Recent.model_validate_json(r[0])
                for r in db.execute(
                    "SELECT recent FROM reports ORDER BY rowid DESC LIMIT ?", (limit,)
                )
            ]

    def read(self, uid, decision=None):
        with self.session() as db:
            db.execute("BEGIN IMMEDIATE" if decision else "BEGIN")
            row = db.execute("SELECT snapshot FROM reports WHERE id=?", (uid,)).fetchone()
            if not row:
                raise missing()
            report = Report.model_validate_json(row[0])
            if report.insights and report.pipeline_version != VERSION:
                report.insights = []
                report.warnings.append(
                    "An older summary was hidden. Run a new comparison to check it with the current rules."
                )
            if decision:
                ids = (
                    [str(r.id) for r in report.requests]
                    if decision.target_kind == "request"
                    else [f.topic.value for f in report.findings]
                )
                if str(decision.target_id) not in ids:
                    raise Problem(
                        "bad_target",
                        "This finding does not exist.",
                        "target_id",
                        "Choose a finding in this report.",
                    )
                event = Review(**decision.model_dump())
                db.execute("INSERT INTO reviews VALUES(?,?)", (uid, event.model_dump_json()))
            report.reviews = [
                Review.model_validate_json(r[0])
                for r in db.execute(
                    "SELECT event FROM reviews WHERE report=? ORDER BY rowid", (uid,)
                )
            ]
            return report

    def delete(self, uid):
        with self.session() as db:
            if not db.execute("DELETE FROM reports WHERE id=?", (uid,)).rowcount:
                raise missing()
