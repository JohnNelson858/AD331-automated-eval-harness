import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from src.schemas import RunReport


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, owner TEXT, created REAL, body TEXT)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS budgets (owner TEXT, created REAL)")

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def save(self, owner, report: RunReport):
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?)",
                (report.id, owner, time.time(), report.model_dump_json()),
            )
            db.execute(
                "DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY created DESC LIMIT 100)"
            )

    def list(self, owner):
        with self.connect() as db:
            return [
                RunReport.model_validate_json(r[0])
                for r in db.execute(
                    "SELECT body FROM runs WHERE owner=? ORDER BY created DESC LIMIT 20", (owner,)
                )
            ]

    def get(self, owner, run_id):
        with self.connect() as db:
            row = db.execute("SELECT body FROM runs WHERE id=? AND owner=?", (run_id, owner)).fetchone()
            return RunReport.model_validate_json(row[0]) if row else None

    def reserve_live_budget(self, owner):
        now = time.time()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM budgets WHERE created<?", (now - 86400,))
            personal = db.execute(
                "SELECT count(*) FROM budgets WHERE owner=? AND created>?", (owner, now - 3600)
            ).fetchone()[0]
            total = db.execute("SELECT count(*) FROM budgets").fetchone()[0]
            if personal >= 3 or total >= 12:
                return False
            db.execute("INSERT INTO budgets VALUES (?, ?)", (owner, now))
            return True

    def export_reports(self, owner):
        return json.dumps([r.model_dump() for r in self.list(owner)])
