"""Task event store — the operations event log behind the dashboard.

SQLite-backed, thread-safe. Every agent/phase transition in any execution
backend (LocalOperationRunner *or* Temporal activity) appends a row here;
the dashboard streams it live over SSE.

Tables
------
runs      : one row per pipeline/summon run (backend = local | temporal)
tasks     : agent-level events (running / done / failed / summoned)
summons   : specialist summon records
reports   : index of saved outlet reports (latest wins)
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id      TEXT PRIMARY KEY,
  kind        TEXT NOT NULL,            -- network_run | outlet_run | summon
  backend     TEXT NOT NULL,            -- local | temporal
  status      TEXT NOT NULL,            -- running | done | failed
  detail      TEXT DEFAULT '',
  started_at  TEXT NOT NULL,
  finished_at TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id    TEXT NOT NULL,
  salon_id  TEXT DEFAULT '',
  agent     TEXT NOT NULL,
  status    TEXT NOT NULL,              -- running | done | failed | summoned
  detail    TEXT DEFAULT '',
  ts        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_run ON tasks(run_id);
CREATE INDEX IF NOT EXISTS idx_tasks_salon ON tasks(salon_id);
CREATE TABLE IF NOT EXISTS summons (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id       TEXT NOT NULL,
  salon_id     TEXT NOT NULL,
  specialist   TEXT NOT NULL,
  reason       TEXT DEFAULT '',
  triggered_by TEXT DEFAULT 'supervisor',
  status       TEXT DEFAULT 'done',
  ts           TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
  salon_id   TEXT PRIMARY KEY,
  run_id     TEXT DEFAULT '',
  path       TEXT NOT NULL,
  health     REAL,
  grade      TEXT,
  urgency    REAL,
  ts         TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class TaskStore:
    def __init__(self, db_path: Path | str = "output/state.db"):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    # ------------------------------------------------------------ writes
    def create_run(self, kind: str, backend: str, detail: str = "") -> str:
        run_id = f"{kind}-{uuid.uuid4().hex[:10]}"
        with self._lock:
            self._conn.execute(
                "INSERT INTO runs(run_id, kind, backend, status, detail, started_at) "
                "VALUES (?,?,?,?,?,?)",
                (run_id, kind, backend, "running", detail, _now()))
            self._conn.commit()
        return run_id

    def finish_run(self, run_id: str, status: str = "done", detail: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE runs SET status=?, detail=?, finished_at=? WHERE run_id=?",
                (status, detail, _now(), run_id))
            self._conn.commit()

    def add_task(self, run_id: str, salon_id: str, agent: str, status: str,
                 detail: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO tasks(run_id, salon_id, agent, status, detail, ts) "
                "VALUES (?,?,?,?,?,?)",
                (run_id, salon_id, agent, status, detail, _now()))
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def emit_fn(self, run_id: str, salon_id: str):
        """Adapter: engine emit(agent, status, detail) → task row."""
        def _emit(agent: str, status: str, detail: str = "") -> None:
            self.add_task(run_id, salon_id, agent, status, detail)
        return _emit

    def add_summon(self, run_id: str, salon_id: str, specialist: str,
                   reason: str, triggered_by: str = "supervisor",
                   status: str = "done") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO summons(run_id, salon_id, specialist, reason, "
                "triggered_by, status, ts) VALUES (?,?,?,?,?,?,?)",
                (run_id, salon_id, specialist, reason, triggered_by, status, _now()))
            self._conn.commit()

    def index_report(self, salon_id: str, run_id: str, path: str, health: float,
                     grade: str, urgency: float) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO reports(salon_id, run_id, path, health, grade, urgency, ts) "
                "VALUES (?,?,?,?,?,?,?) "
                "ON CONFLICT(salon_id) DO UPDATE SET run_id=excluded.run_id, "
                "path=excluded.path, health=excluded.health, grade=excluded.grade, "
                "urgency=excluded.urgency, ts=excluded.ts",
                (salon_id, run_id, path, health, grade, urgency, _now()))
            self._conn.commit()

    # ------------------------------------------------------------- reads
    def recent_tasks(self, after_id: int = 0, limit: int = 500,
                     salon_id: str = "") -> List[Dict]:
        q = "SELECT * FROM tasks WHERE id > ?"
        args: list = [after_id]
        if salon_id:
            q += " AND salon_id = ?"
            args.append(salon_id)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [dict(r) for r in reversed(rows)]

    def runs(self, limit: int = 30) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM runs ORDER BY started_at DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(r) for r in rows]

    def summons(self, salon_id: str = "", limit: int = 100) -> List[Dict]:
        q = "SELECT * FROM summons"
        args: list = []
        if salon_id:
            q += " WHERE salon_id = ?"
            args.append(salon_id)
        q += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(q, args).fetchall()
        return [dict(r) for r in rows]

    def report_index(self) -> List[Dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM reports ORDER BY ts DESC").fetchall()
        return [dict(r) for r in rows]

    def stats(self) -> Dict:
        with self._lock:
            tasks = {r["status"]: r["c"] for r in self._conn.execute(
                "SELECT status, COUNT(*) c FROM tasks GROUP BY status")}
            runs = {r["status"]: r["c"] for r in self._conn.execute(
                "SELECT status, COUNT(*) c FROM runs GROUP BY status")}
        return {"tasks": tasks, "runs": runs}

    def close(self) -> None:
        with self._lock:
            self._conn.close()
