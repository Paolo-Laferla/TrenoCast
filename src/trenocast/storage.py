"""SQLite storage: no server, one file, easy to copy into notebooks later."""

from __future__ import annotations

import gzip
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from .viaggiatreno import Departure, StopEvent

SCHEMA = """
CREATE TABLE IF NOT EXISTS trains (
    train_key     TEXT PRIMARY KEY,
    number        INTEGER NOT NULL,
    category      TEXT,
    origin_code   TEXT NOT NULL,
    departure_ms  INTEGER NOT NULL,  -- midnight of the travel day (ViaggiaTreno run id)
    destination   TEXT,
    scheduled_ms  INTEGER,           -- scheduled departure from the board station
    on_corridor   INTEGER,           -- NULL = unknown yet, 1 = serves both ends, 0 = not
    finished      INTEGER NOT NULL DEFAULT 0,
    first_seen_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS snapshots (
    train_key    TEXT NOT NULL,
    observed_ms  INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    raw_gz       BLOB NOT NULL,      -- full andamentoTreno JSON, gzipped
    PRIMARY KEY (train_key, observed_ms)
);
CREATE TABLE IF NOT EXISTS stop_latest (
    train_key     TEXT NOT NULL,
    seq           INTEGER NOT NULL,
    station_id    TEXT,
    station_name  TEXT,
    sched_arr_ms  INTEGER,
    actual_arr_ms INTEGER,
    sched_dep_ms  INTEGER,
    actual_dep_ms INTEGER,
    delay_arr_min INTEGER,
    delay_dep_min INTEGER,
    updated_ms    INTEGER NOT NULL,
    PRIMARY KEY (train_key, seq)
);
CREATE TABLE IF NOT EXISTS polls (
    started_ms  INTEGER PRIMARY KEY,
    finished_ms INTEGER,
    trains_seen INTEGER,
    snapshots   INTEGER,
    errors      INTEGER
);
"""


class Store:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Wait for another run (e.g. a manual one) instead of failing with "database is locked".
        self.db = sqlite3.connect(self.path, timeout=120)
        self.db.executescript(SCHEMA)
        cols = {row[1] for row in self.db.execute("PRAGMA table_info(trains)")}
        if "scheduled_ms" not in cols:  # databases created by v0.1.0
            self.db.execute("ALTER TABLE trains ADD COLUMN scheduled_ms INTEGER")
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 2:
            # v0.1 missed Bologna's high-speed platforms (S05046): re-check trains marked off-route.
            self.db.execute("UPDATE trains SET on_corridor = NULL WHERE on_corridor = 0")
            self.db.execute("PRAGMA user_version = 2")
            self.db.commit()

    def close(self) -> None:
        self.db.close()

    def add_train(self, dep: Departure, now_ms: int) -> None:
        self.db.execute(
            "INSERT INTO trains (train_key, number, category, origin_code, departure_ms, destination, scheduled_ms,"
            " first_seen_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(train_key) DO UPDATE SET scheduled_ms = COALESCE(trains.scheduled_ms, excluded.scheduled_ms)",
            (dep.key, dep.number, dep.category, dep.origin_code, dep.departure_ms, dep.destination, dep.scheduled_ms, now_ms),
        )

    def active_trains(self, now_ms: int, max_age_h: float = 8) -> list[tuple[str, str, int, int]]:
        """Trains not finished, not known to be off-corridor, scheduled to leave the board station within max_age_h."""
        cutoff = now_ms - int(max_age_h * 3600 * 1000)
        rows = self.db.execute(
            "SELECT train_key, origin_code, number, departure_ms FROM trains"
            " WHERE finished = 0 AND (on_corridor IS NULL OR on_corridor = 1)"
            " AND COALESCE(scheduled_ms, departure_ms) >= ?",
            (cutoff,),
        )
        return list(rows)

    def mark(self, train_key: str, *, on_corridor: bool | None = None, finished: bool | None = None) -> None:
        if on_corridor is not None:
            self.db.execute("UPDATE trains SET on_corridor = ? WHERE train_key = ?", (int(on_corridor), train_key))
        if finished is not None:
            self.db.execute("UPDATE trains SET finished = ? WHERE train_key = ?", (int(finished), train_key))

    def add_snapshot(self, train_key: str, observed_ms: int, status: dict[str, Any]) -> bool:
        """Store the raw status if it changed since the last snapshot. Returns True if stored."""
        raw = json.dumps(status, sort_keys=True, separators=(",", ":")).encode()
        digest = hashlib.sha256(raw).hexdigest()
        last = self.db.execute(
            "SELECT content_hash FROM snapshots WHERE train_key = ? ORDER BY observed_ms DESC LIMIT 1", (train_key,)
        ).fetchone()
        if last and last[0] == digest:
            return False
        self.db.execute(
            "INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?)", (train_key, observed_ms, digest, gzip.compress(raw))
        )
        return True

    def upsert_stops(self, train_key: str, stops: list[StopEvent], now_ms: int) -> None:
        self.db.executemany(
            "INSERT OR REPLACE INTO stop_latest VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    train_key,
                    s.seq,
                    s.station_id,
                    s.station_name,
                    s.sched_arr_ms,
                    s.actual_arr_ms,
                    s.sched_dep_ms,
                    s.actual_dep_ms,
                    s.delay_arr_min,
                    s.delay_dep_min,
                    now_ms,
                )
                for s in stops
            ],
        )

    def log_poll(self, started_ms: int, finished_ms: int, trains_seen: int, snapshots: int, errors: int) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO polls VALUES (?, ?, ?, ?, ?)", (started_ms, finished_ms, trains_seen, snapshots, errors)
        )

    def commit(self) -> None:
        self.db.commit()

    def stats(self) -> dict[str, Any]:
        q = lambda sql: self.db.execute(sql).fetchone()[0]
        return {
            "trains_total": q("SELECT COUNT(*) FROM trains"),
            "trains_on_corridor": q("SELECT COUNT(*) FROM trains WHERE on_corridor = 1"),
            "trains_finished": q("SELECT COUNT(*) FROM trains WHERE on_corridor = 1 AND finished = 1"),
            "snapshots": q("SELECT COUNT(*) FROM snapshots"),
            "polls": q("SELECT COUNT(*) FROM polls"),
            "polls_with_errors": q("SELECT COUNT(*) FROM polls WHERE errors > 0"),
            "last_poll_ms": q("SELECT MAX(started_ms) FROM polls"),
        }
