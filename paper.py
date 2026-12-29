"""Simulated trades only. This module has no exchange or broker integration."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path


FEE_RATE_PER_SIDE = 0.001


def _connect(path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS paper_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        opened_at TEXT NOT NULL, closed_at TEXT,
        symbol TEXT NOT NULL, side TEXT NOT NULL,
        entry REAL NOT NULL, stop REAL NOT NULL, units REAL NOT NULL,
        status TEXT NOT NULL, exit_price REAL, gross_pnl REAL, fees REAL, net_pnl REAL
    )""")
    return conn


def open_trade(path: str, symbol: str, side: str, entry: float, stop: float,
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
    with _connect(path) as conn:
        cur = conn.execute(
            "INSERT INTO paper_trades(opened_at,symbol,side,entry,stop,units,status) VALUES(?,?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), symbol, side, entry, stop, units, "OPEN"),
        )
        return int(cur.lastrowid)


def close_trade(path: str, trade_id: int, exit_price: float) -> dict:
    if exit_price <= 0:
        raise ValueError("Exit price must be positive")
    with _connect(path) as conn:
        row = conn.execute("SELECT * FROM paper_trades WHERE id=? AND status='OPEN'",
                           (trade_id,)).fetchone()
        if row is None:
            raise ValueError("Open paper trade not found")
        direction = 1 if row["side"] == "LONG" else -1
        gross = (exit_price - row["entry"]) * row["units"] * direction
        fees = (row["entry"] + exit_price) * row["units"] * FEE_RATE_PER_SIDE
        net = gross - fees
        conn.execute(
            "UPDATE paper_trades SET closed_at=?,status='CLOSED',exit_price=?,gross_pnl=?,fees=?,net_pnl=? WHERE id=?",
            (datetime.now(timezone.utc).isoformat(), exit_price, gross, fees, net, trade_id),
        )
        return {"id": trade_id, "gross_pnl": gross, "fees": fees, "net_pnl": net}


def list_trades(path: str, limit: int = 10) -> list[dict]:
    with _connect(path) as conn:
        rows = conn.execute("SELECT * FROM paper_trades ORDER BY id DESC LIMIT ?",
                            (max(1, min(limit, 50)),)).fetchall()
        return [dict(row) for row in rows]
