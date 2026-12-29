"""Application configuration. Exchange credentials are intentionally unsupported."""
from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _csv_ints(value: str) -> frozenset[int]:
    values = set()
    for item in value.split(","):
        item = item.strip()
        if item:
            try:
                values.add(int(item))
            except ValueError as exc:
                raise ValueError("TELEGRAM_ALLOWED_USER_IDS must contain numeric IDs only") from exc
    return frozenset(values)


@dataclass(frozen=True)
class Settings:
    telegram_token: str
    allowed_user_ids: frozenset[int]
    binance_base_url: str
    default_symbol: str
    default_timeframe: str
    request_timeout: float
    default_capital: float
    default_risk_percent: float
    max_risk_percent: float
    database_path: str
    database_url: str

    @property
    def database_target(self) -> str:
        return self.database_url or self.database_path


def load_settings() -> Settings:
    base_url = os.getenv("BINANCE_BASE_URL", "https://api.binance.com").rstrip("/")
    if not base_url.startswith("https://"):
        raise ValueError("BINANCE_BASE_URL must use HTTPS")
    max_risk = float(os.getenv("MAX_RISK_PERCENT", "1.0"))
    default_risk = float(os.getenv("DEFAULT_RISK_PERCENT", "0.5"))
    if not (0 < default_risk <= max_risk <= 1.0):
        raise ValueError("Risk percentages must satisfy 0 < default <= max <= 1.0")
    database_url = os.getenv("DATABASE_URL", "").strip()
    database_path = os.getenv("DATABASE_PATH", "/tmp/rnasaks.sqlite3" if os.getenv("VERCEL") else "data/rnasaks.sqlite3")
    return Settings(
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        allowed_user_ids=_csv_ints(os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")),
        binance_base_url=base_url,
        default_symbol=os.getenv("DEFAULT_SYMBOL", "BTCUSDT").upper(),
        default_timeframe=os.getenv("DEFAULT_TIMEFRAME", "1h"),
        request_timeout=float(os.getenv("REQUEST_TIMEOUT_SECONDS", "12")),
        default_capital=float(os.getenv("DEFAULT_ACCOUNT_CAPITAL", "10000")),
        default_risk_percent=default_risk,
        max_risk_percent=max_risk,
        database_path=database_path,
        database_url=database_url,
    )
