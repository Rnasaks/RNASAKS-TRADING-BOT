"""Local SQLite event journal. Does not store credentials or exchange account data."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from datetime import datetime, timezone


def init_db(path: str) -> None:
    db = Path(path)
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            user_id INTEGER,
            event_type TEXT NOT NULL,
            detail TEXT NOT NULL
        )""")
        conn.commit()


def log_event(path: str, user_id: int | None, event_type: str, detail: str) -> None:
    init_db(path)
    with sqlite3.connect(path) as conn:
        conn.execute(
            "INSERT INTO events(created_at,user_id,event_type,detail) VALUES(?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), user_id, event_type, detail[:500]),
        )
        conn.commit()
