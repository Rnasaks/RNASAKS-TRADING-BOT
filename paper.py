"""Simulated trades only. No exchange or broker integration is present."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

FEE_RATE_PER_SIDE = 0.001


def _is_postgres(target: str) -> bool:
    return target.startswith(("postgres://", "postgresql://"))


def _connect(target: str):
    if _is_postgres(target):
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("Postgres DATABASE_URL is set but psycopg is not installed") from exc
        conn = psycopg.connect(target, row_factory=dict_row)
        conn.execute("""CREATE TABLE IF NOT EXISTS paper_trades (
            id BIGSERIAL PRIMARY KEY,
            opened_at TIMESTAMPTZ NOT NULL, closed_at TIMESTAMPTZ,
            symbol TEXT NOT NULL, side TEXT NOT NULL,
            entry DOUBLE PRECISION NOT NULL, stop DOUBLE PRECISION NOT NULL,
            units DOUBLE PRECISION NOT NULL, status TEXT NOT NULL,
            exit_price DOUBLE PRECISION, gross_pnl DOUBLE PRECISION,
            fees DOUBLE PRECISION, net_pnl DOUBLE PRECISION
        )""")
        return conn
    db = Path(target)
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS paper_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        opened_at TEXT NOT NULL, closed_at TEXT,
        symbol TEXT NOT NULL, side TEXT NOT NULL,
        entry REAL NOT NULL, stop REAL NOT NULL, units REAL NOT NULL,
        status TEXT NOT NULL, exit_price REAL, gross_pnl REAL, fees REAL, net_pnl REAL
    )""")
    return conn


def open_trade(target: str, symbol: str, side: str, entry: float, stop: float,
               units: float, capital: float, max_risk_percent: float) -> int:
    symbol = symbol.upper().strip()
    side = side.upper().strip()
    if not symbol.isalnum() or side not in {"LONG", "SHORT"}:
        raise ValueError("Use a valid symbol and side LONG or SHORT")
    if min(entry, stop, units, capital, max_risk_percent) <= 0 or entry == stop:
        raise ValueError("Prices, units, capital and risk limit must be positive; entry != stop")
    if side == "LONG" and stop >= entry:
        raise ValueError("A LONG paper stop must be below entry")
    if side == "SHORT" and stop <= entry:
        raise ValueError("A SHORT paper stop must be above entry")
    if max_risk_percent > 1.0:
        raise ValueError("Risk ceiling cannot exceed 1.0%")
    risk_amount = abs(entry - stop) * units
    risk_limit = capital * max_risk_percent / 100
    if risk_amount > risk_limit:
        raise ValueError(f"Simulated stop risk {risk_amount:.4f} exceeds limit {risk_limit:.4f}")
    with _connect(target) as conn:
        if _is_postgres(target):
            row = conn.execute(
                "INSERT INTO paper_trades(opened_at,symbol,side,entry,stop,units,status) "
                "VALUES(%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (datetime.now(timezone.utc), symbol, side, entry, stop, units, "OPEN"),
            ).fetchone()
            return int(row["id"])
        cur = conn.execute(
            "INSERT INTO paper_trades(opened_at,symbol,side,entry,stop,units,status) VALUES(?,?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), symbol, side, entry, stop, units, "OPEN"),
        )
        return int(cur.lastrowid)


def close_trade(target: str, trade_id: int, exit_price: float) -> dict:
    if exit_price <= 0:
        raise ValueError("Exit price must be positive")
    placeholder = "%s" if _is_postgres(target) else "?"
    with _connect(target) as conn:
        row = conn.execute(
            f"SELECT * FROM paper_trades WHERE id={placeholder} AND status='OPEN'",
            (trade_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Open paper trade not found")
        direction = 1 if row["side"] == "LONG" else -1
        gross = (exit_price - row["entry"]) * row["units"] * direction
        fees = (row["entry"] + exit_price) * row["units"] * FEE_RATE_PER_SIDE
        net = gross - fees
        now = datetime.now(timezone.utc)
        if _is_postgres(target):
            conn.execute(
                "UPDATE paper_trades SET closed_at=%s,status='CLOSED',exit_price=%s,"
                "gross_pnl=%s,fees=%s,net_pnl=%s WHERE id=%s",
                (now, exit_price, gross, fees, net, trade_id),
            )
        else:
            conn.execute(
                "UPDATE paper_trades SET closed_at=?,status='CLOSED',exit_price=?,gross_pnl=?,fees=?,net_pnl=? WHERE id=?",
                (now.isoformat(), exit_price, gross, fees, net, trade_id),
            )
        return {"id": trade_id, "gross_pnl": gross, "fees": fees, "net_pnl": net}


def list_trades(target: str, limit: int = 10) -> list[dict]:
    placeholder = "%s" if _is_postgres(target) else "?"
    with _connect(target) as conn:
        rows = conn.execute(
            f"SELECT * FROM paper_trades ORDER BY id DESC LIMIT {placeholder}",
            (max(1, min(limit, 50)),),
        ).fetchall()
        return [dict(row) for row in rows]
