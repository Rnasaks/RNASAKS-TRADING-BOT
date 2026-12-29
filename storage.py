"""Event journal and webhook idempotency backed by Postgres or local SQLite."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def _is_postgres(target: str) -> bool:
    return target.startswith(("postgres://", "postgresql://"))


def init_db(target: str) -> None:
    if _is_postgres(target):
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("Postgres DATABASE_URL is set but psycopg is not installed") from exc
        with psycopg.connect(target) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS events (
                id BIGSERIAL PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL,
                user_id BIGINT,
                event_type TEXT NOT NULL,
                detail TEXT NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS telegram_updates (
                update_id BIGINT PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL
            )""")
        return
    db = Path(target)
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            user_id INTEGER,
            event_type TEXT NOT NULL,
            detail TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS telegram_updates (
            update_id INTEGER PRIMARY KEY,
            created_at TEXT NOT NULL
        )""")
        conn.commit()


def log_event(target: str, user_id: int | None, event_type: str, detail: str) -> None:
    init_db(target)
    created_at = datetime.now(timezone.utc)
    if _is_postgres(target):
        import psycopg
        with psycopg.connect(target) as conn:
            conn.execute(
                "INSERT INTO events(created_at,user_id,event_type,detail) VALUES(%s,%s,%s,%s)",
                (created_at, user_id, event_type, detail[:500]),
            )
        return
    with sqlite3.connect(target) as conn:
        conn.execute(
            "INSERT INTO events(created_at,user_id,event_type,detail) VALUES(?,?,?,?)",
            (created_at.isoformat(), user_id, event_type, detail[:500]),
        )
        conn.commit()


def claim_update(target: str, update_id: int) -> bool:
    """Atomically claim a Telegram update so webhook retries are not processed twice."""
    init_db(target)
    now = datetime.now(timezone.utc)
    if _is_postgres(target):
        import psycopg
        with psycopg.connect(target) as conn:
            row = conn.execute(
                "INSERT INTO telegram_updates(update_id,created_at) VALUES(%s,%s) "
                "ON CONFLICT (update_id) DO NOTHING RETURNING update_id",
                (update_id, now),
            ).fetchone()
            return row is not None
    with sqlite3.connect(target) as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO telegram_updates(update_id,created_at) VALUES(?,?)",
            (update_id, now.isoformat()),
        )
        conn.commit()
        return cur.rowcount == 1


def release_update(target: str, update_id: int) -> None:
    """Allow Telegram to retry an update if processing failed before completion."""
    if _is_postgres(target):
        import psycopg
        with psycopg.connect(target) as conn:
            conn.execute("DELETE FROM telegram_updates WHERE update_id=%s", (update_id,))
        return
    with sqlite3.connect(target) as conn:
        conn.execute("DELETE FROM telegram_updates WHERE update_id=?", (update_id,))
        conn.commit()
