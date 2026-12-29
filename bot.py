"""Telegram interface. Only public market-data reads and local calculations are allowed."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from config import load_settings
from indicators import candles_to_frame, summarize
from market_data import BinancePublicClient, MarketDataError, VALID_INTERVALS
from risk import position_size
from skills import SKILLS, COMMAND_STATUS
from storage import log_event, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("rnasaks")


def authorized(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    settings = context.application.bot_data["settings"]
    user = update.effective_user
    return bool(user and settings.allowed_user_ids and user.id in settings.allowed_user_ids)


async def deny(update: Update) -> None:
    if update.effective_message:
        await update.effective_message.reply_text(
            "Access denied. Configure your numeric Telegram ID in TELEGRAM_ALLOWED_USER_IDS."
        )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    await update.effective_message.reply_text(
        "RNASAKS AI TRADING BOT\nMode: STRICT ANALYSIS-ONLY\n"
        "No exchange orders, broker execution or withdrawals.\n"
        "Use /help to view commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    await update.effective_message.reply_text(
        "AVAILABLE COMMANDS\n"
        "/price [BTCUSDT] - public 24h ticker\n"
        "/analyze [5m|15m|1h|4h|1d] - technical snapshot\n"
        "/signal - descriptive status only; no buy/sell calls\n"
        "/risk - risk calculator instructions\n"
        "/budget capital risk_pct entry stop - position-size math\n"
        "/skills - eleven-skill registry\n/status - service status\n"
        "Planned: /news /entry /exit /backtest /paper /alerts /journal /ai /settings"
    )


async def price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    symbol = context.args[0].upper() if context.args else settings.default_symbol
    try:
        data = await context.application.bot_data["market"].ticker(symbol)
        await update.effective_message.reply_text(
            f"{data['symbol']} | Binance Spot public data\n"
            f"Last: {data['last_price']:,.4f}\n24h change: {data['price_change_percent']:.2f}%\n"
            f"24h high/low: {data['high_24h']:,.4f} / {data['low_24h']:,.4f}\n"
            f"24h base volume: {data['volume_24h']:,.4f}\n"
            f"Retrieved UTC: {datetime.fromtimestamp(data['retrieved_at'], timezone.utc).isoformat()}\n"
            "Data is informational, not an execution instruction."
        )
        log_event(settings.database_path, update.effective_user.id, "price", symbol)
    except (ValueError, MarketDataError, KeyError) as exc:
        await update.effective_message.reply_text(f"Market data unavailable: {exc}")


async def analyze(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    interval = context.args[0].lower() if context.args else settings.default_timeframe
    if interval not in VALID_INTERVALS:
        return await update.effective_message.reply_text("Use timeframe: 5m, 15m, 1h, 4h or 1d.")
    try:
        rows = await context.application.bot_data["market"].klines(settings.default_symbol, interval, 250)
        result = summarize(candles_to_frame(rows))
        fmt = lambda value: "n/a" if value is None else f"{value:,.4f}"
        await update.effective_message.reply_text(
            f"TECHNICAL SNAPSHOT | {settings.default_symbol} | {interval}\n"
            f"Last candle close: {fmt(result['close'])}\nTrend context: {result['trend']}\n"
            f"EMA 20/50/200: {fmt(result['ema20'])} / {fmt(result['ema50'])} / {fmt(result['ema200'])}\n"
            f"RSI(14): {fmt(result['rsi14'])}\nMACD / Signal: {fmt(result['macd'])} / {fmt(result['macd_signal'])}\n"
            f"ATR(14): {fmt(result['atr14'])}\nVolume / 20 avg: {fmt(result['volume'])} / {fmt(result['volume_sma20'])}\n"
            f"Last candle complete: {'Yes' if result['candle_complete'] else 'NO — FORMING'}\n"
            "Interpretation is descriptive only. Indicators can lag; verify structure, liquidity and risk independently.\n"
            "No buy/sell signal is generated."
        )
        log_event(settings.database_path, update.effective_user.id, "analyze", interval)
    except (ValueError, MarketDataError, KeyError, IndexError) as exc:
        await update.effective_message.reply_text(f"Analysis unavailable: {exc}")


async def signal_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    await update.effective_message.reply_text(
        "SIGNAL MODULE: ANALYSIS-ONLY\n"
        "This bot does not issue buy/sell calls. Run /analyze to inspect market context. "
        "If data is incomplete, stale or conflicting, the correct status is WAIT / NO ACTION."
    )


async def risk_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    await update.effective_message.reply_text(
        f"RISK CALCULATOR\nDefault capital: {settings.default_capital:.2f}\n"
        f"Default hypothetical risk: {settings.default_risk_percent:.2f}%\n"
        f"Configured hard ceiling: {settings.max_risk_percent:.2f}%\n"
        "Use /budget capital risk_percent entry_price stop_price\n"
        "Formula: risk amount = capital × risk%; units = risk amount ÷ |entry − stop|. "
        "Fees, slippage and contract specifications are not included yet."
    )


async def budget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    if len(context.args) != 4:
        return await update.effective_message.reply_text("Usage: /budget capital risk_pct entry_price stop_price")
    try:
        capital, risk_pct, entry, stop = map(float, context.args)
        result = position_size(capital, risk_pct, entry, stop, settings.max_risk_percent)
        await update.effective_message.reply_text(
            "HYPOTHETICAL POSITION-SIZE CALCULATION\n"
            f"Capital: {result['capital']:,.2f}\nRisk budget: {result['risk_amount']:,.2f} ({risk_pct:.2f}%)\n"
            f"Price distance: {result['price_distance']:,.6f}\nUnits (before fees/slippage): {result['units']:,.8f}\n"
            f"Notional exposure: {result['notional']:,.2f}\n"
            "Calculation only — not an order and not a trade recommendation."
        )
        log_event(settings.database_path, update.effective_user.id, "budget", f"risk={risk_pct}")
    except (ValueError, OverflowError) as exc:
        await update.effective_message.reply_text(f"Invalid inputs: {exc}")


async def skills(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    lines = [f"{name} — {status.upper()}: {description}" for name, description, status in SKILLS]
    await update.effective_message.reply_text("SKILL REGISTRY\n" + "\n".join(lines))


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    await update.effective_message.reply_text(
        "SERVICE STATUS: RUNNING\nMode: STRICT ANALYSIS-ONLY\n"
        "Exchange: Binance Spot public endpoints only\n"
        f"Default symbol: {settings.default_symbol}\n"
        "AI providers: not connected in this release\n"
        "Dashboard: not implemented yet\n"
        "Live order execution: NOT AVAILABLE BY DESIGN"
    )


async def planned(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    command = update.effective_message.text.split()[0].lstrip("/").split("@")[0]
    await update.effective_message.reply_text(
        f"/{command} is registered in the roadmap but is not implemented in this release. "
        "It will not simulate a result or claim the feature is active."
    )


def build_application():
    settings = load_settings()
    if not settings.telegram_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing. Copy .env.example to .env and configure it.")
    if not settings.allowed_user_ids:
        raise RuntimeError("TELEGRAM_ALLOWED_USER_IDS is empty. Configure your Telegram numeric ID; access is fail-closed.")
    init_db(settings.database_path)
    from market_data import BinancePublicClient
    app = Application.builder().token(settings.telegram_token).build()
    app.bot_data["settings"] = settings
    app.bot_data["market"] = BinancePublicClient(settings.binance_base_url, settings.request_timeout)
    handlers = [
        ("start", start), ("help", help_command), ("price", price),
        ("analyze", analyze), ("signal", signal_command), ("risk", risk_command),
        ("budget", budget), ("skills", skills), ("status", status),
    ]
    for command, callback in handlers:
        app.add_handler(CommandHandler(command, callback))
    for command in COMMAND_STATUS:
        app.add_handler(CommandHandler(command, planned))
    return app


if __name__ == "__main__":
    build_application().run_polling()
