"""Telegram interface. Public market data, local calculations and simulated paper trades only."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from telegram import Update, BotCommand
from telegram.ext import Application, CommandHandler, ContextTypes

from config import load_settings
from indicators import candles_to_frame, summarize
from market_data import BinancePublicClient, MarketDataError, VALID_INTERVALS
from risk import position_size
from skills import SKILLS, COMMAND_STATUS
from storage import log_event, init_db
from paper import open_trade, close_trade, list_trades
from backtest import run_ema_backtest
from ai_review import dual_review
from scanner import run_market_scan

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("rnasaks")

BOT_COMMANDS = [
    BotCommand("start", "Start the bot"),
    BotCommand("help", "Show all commands and usage"),
    BotCommand("status", "Check service and feature status"),
    BotCommand("price", "Get Binance Spot price data"),
    BotCommand("analyze", "Technical analysis: /analyze 1h"),
    BotCommand("signal", "View analysis-only signal policy"),
    BotCommand("ai", "Request independent AI reviews"),
    BotCommand("risk", "Show risk calculator guidance"),
    BotCommand("budget", "Calculate hypothetical position size"),
    BotCommand("backtest", "Run historical EMA simulation"),
    BotCommand("paper", "Manage simulated paper trades"),
    BotCommand("journal", "View paper-trade journal"),
    BotCommand("skills", "View module availability"),
    BotCommand("scanner", "Scan top 50 USDT pairs on 15m/1h/4h"),
    BotCommand("news", "Planned: market news"),
    BotCommand("entry", "Planned: entry scenario planner"),
    BotCommand("exit", "Planned: exit scenario planner"),
    BotCommand("alerts", "Planned: market alerts"),
    BotCommand("settings", "Planned: bot settings"),
]


async def register_telegram_commands(app: Application) -> None:
    """Publish commands to Telegram's three-line bot menu."""
    try:
        await app.bot.set_my_commands(BOT_COMMANDS)
        from telegram import MenuButtonCommands
        await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
        log.info("Registered %d Telegram bot menu commands", len(BOT_COMMANDS))
    except Exception:
        log.exception("Telegram command-menu registration failed")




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
        "Binance public market data + local calculations + simulated paper trades.\n"
        "No exchange orders, broker execution or withdrawals.\nUse /help to view commands."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    await update.effective_message.reply_text(
        "AVAILABLE COMMANDS\n"
        "/price [BTCUSDT] - public 24h ticker\n"
        "/analyze [5m|15m|1h|4h|1d] - technical snapshot\n"
        "/signal - descriptive status only; no buy/sell calls\n"
        "/ai [timeframe] - independent Claude + OpenAI review\n"
        "/risk - risk calculator instructions\n"
        "/budget capital risk_pct entry stop - position-size math\n"
        "/backtest [timeframe] [fastEMA] [slowEMA] - historical simulation\n"
        "/paper open LONG|SHORT entry stop units [symbol]\n"
        "/paper close trade_id exit_price - close simulated trade\n"
        "/journal - recent simulated trade journal\n"
        "/skills - eleven-skill registry\n/status - service status\n"
        "/scanner - scan top 50 USDT Spot pairs across 15m/1h/4h\n"
        "Planned: /news /entry /exit /alerts /settings"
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
        log_event(settings.database_target, update.effective_user.id, "price", symbol)
    except (ValueError, MarketDataError, KeyError) as exc:
        await update.effective_message.reply_text(f"Market data unavailable: {exc}")


async def _snapshot(context: ContextTypes.DEFAULT_TYPE, interval: str, symbol: str | None = None) -> tuple[dict, object]:
    settings = context.application.bot_data["settings"]
    selected_symbol = symbol or settings.default_symbol
    rows = await context.application.bot_data["market"].klines(selected_symbol, interval, 250)
    frame = candles_to_frame(rows)
    return summarize(frame), frame


async def analyze(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    args = [item.strip() for item in context.args]
    symbol = settings.default_symbol
    interval = settings.default_timeframe
    if len(args) == 1:
        candidate = args[0].lower()
        if candidate in VALID_INTERVALS:
            interval = candidate
        else:
            symbol = args[0].upper()
    elif len(args) == 2:
        symbol, interval = args[0].upper(), args[1].lower()
    elif len(args) > 2:
        return await update.effective_message.reply_text(
            "Usage: /analyze [SYMBOL] [TIMEFRAME]\n"
            "Examples: /analyze 1h | /analyze BTCUSDT 4h"
        )
    if not symbol.isalnum() or not 5 <= len(symbol) <= 20:
        return await update.effective_message.reply_text("Invalid symbol. Example: BTCUSDT")
    if interval not in VALID_INTERVALS:
        return await update.effective_message.reply_text(
            "Use timeframe: 5m, 15m, 1h, 4h or 1d.\n"
            "Examples: /analyze BTCUSDT 1h | /analyze BTCUSDT 4h"
        )
    try:
        result, _ = await _snapshot(context, interval, symbol)
        fmt = lambda value: "n/a" if value is None else f"{value:,.4f}"
        await update.effective_message.reply_text(
            f"TECHNICAL SNAPSHOT | {symbol} | {interval}\n"
            f"Last candle close: {fmt(result['close'])}\nTrend context: {result['trend']}\n"
            f"EMA 20/50/200: {fmt(result['ema20'])} / {fmt(result['ema50'])} / {fmt(result['ema200'])}\n"
            f"RSI(14): {fmt(result['rsi14'])}\nMACD / Signal: {fmt(result['macd'])} / {fmt(result['macd_signal'])}\n"
            f"ATR(14): {fmt(result['atr14'])}\nVolume / 20 avg: {fmt(result['volume'])} / {fmt(result['volume_sma20'])}\n"
            f"Last candle complete: {'Yes' if result['candle_complete'] else 'NO — FORMING'}\n"
            "Interpretation is descriptive only. Indicators can lag; verify structure, liquidity and risk independently.\n"
            "No buy/sell signal is generated."
        )
        log_event(settings.database_target, update.effective_user.id, "analyze", interval)
    except (ValueError, MarketDataError, KeyError, IndexError) as exc:
        await update.effective_message.reply_text(f"Analysis unavailable: {exc}")


async def ai_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    interval = context.args[0].lower() if context.args else "1h"
    if interval not in VALID_INTERVALS:
        return await update.effective_message.reply_text("Use timeframe: 5m, 15m, 1h, 4h or 1d.")
    try:
        snapshot, _ = await _snapshot(context, interval)
        await update.effective_message.reply_text("Requesting independent AI reviews. This may take a few seconds.")
        reviews = await dual_review({"symbol": context.application.bot_data["settings"].default_symbol,
                                     "timeframe": interval, "market_snapshot": snapshot})
        for provider in ("openai", "claude"):
            text = reviews[provider]
            await update.effective_message.reply_text(
                f"{provider.upper()} REVIEW\n{text[:3500]}"
            )
        if reviews["both_available"]:
            await update.effective_message.reply_text(
                "Comparison: both provider outputs are available. Compare their evidence and disagreements manually; "
                "no automated consensus is treated as a trade signal."
            )
        else:
            await update.effective_message.reply_text(
                "Dual review incomplete. Configure both provider API keys and check provider availability. "
                "Do not treat a single provider as consensus."
            )
    except (ValueError, MarketDataError, KeyError, IndexError) as exc:
        await update.effective_message.reply_text(f"AI review unavailable: {exc}")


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
        "Fees and slippage are excluded from this calculator."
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
        log_event(settings.database_target, update.effective_user.id, "budget", f"risk={risk_pct}")
    except (ValueError, OverflowError) as exc:
        await update.effective_message.reply_text(f"Invalid inputs: {exc}")


async def backtest_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    interval = context.args[0].lower() if context.args else "1h"
    if interval not in VALID_INTERVALS:
        return await update.effective_message.reply_text("Use timeframe: 5m, 15m, 1h, 4h or 1d.")
    try:
        fast = int(context.args[1]) if len(context.args) > 1 else 20
        slow = int(context.args[2]) if len(context.args) > 2 else 50
        settings = context.application.bot_data["settings"]
        rows = await context.application.bot_data["market"].klines(settings.default_symbol, interval, 1000)
        result = run_ema_backtest(candles_to_frame(rows), fast, slow)
        await update.effective_message.reply_text(
            f"HISTORICAL SIMULATION | {settings.default_symbol} | {interval}\n"
            f"Bars: {result['bars']} | EMA: {fast}/{slow}\n"
            f"Trade events: {result['trade_events']}\n"
            f"Simulated total return: {result['total_return_pct']:.2f}%\n"
            f"Maximum drawdown: {result['max_drawdown_pct']:.2f}%\n"
            f"Fee / slippage assumption per side: {result['fee_rate_pct_per_side']:.2f}% / "
            f"{result['slippage_rate_pct_per_side']:.2f}%\n"
            f"Method: {result['method']}\n"
            "Historical simulation only. No out-of-sample validation; not a forecast or trade instruction."
        )
        log_event(settings.database_target, update.effective_user.id, "backtest", interval)
    except (ValueError, MarketDataError, KeyError, IndexError) as exc:
        await update.effective_message.reply_text(f"Backtest unavailable: {exc}")


async def paper_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    if not context.args:
        return await update.effective_message.reply_text(
            "Paper only.\nOpen: /paper open LONG|SHORT entry stop units [symbol]\n"
            "Close: /paper close trade_id exit_price"
        )
    try:
        action = context.args[0].lower()
        if action == "open" and len(context.args) in (5, 6):
            side, entry, stop, units = context.args[1:5]
            symbol = context.args[5] if len(context.args) == 6 else settings.default_symbol
            trade_id = open_trade(settings.database_target, symbol, side, float(entry), float(stop),
                                  float(units), settings.default_capital, settings.max_risk_percent)
            await update.effective_message.reply_text(
                f"SIMULATED PAPER TRADE OPENED | ID {trade_id}\n{symbol.upper()} {side.upper()}\n"
                f"Entry {float(entry):.6f} | Stop {float(stop):.6f} | Units {float(units):.8f}\n"
                "No exchange order was sent."
            )
        elif action == "close" and len(context.args) == 3:
            result = close_trade(settings.database_target, int(context.args[1]), float(context.args[2]))
            await update.effective_message.reply_text(
                f"SIMULATED PAPER TRADE CLOSED | ID {result['id']}\n"
                f"Gross PnL: {result['gross_pnl']:.4f}\nFees: {result['fees']:.4f}\n"
                f"Net PnL: {result['net_pnl']:.4f}\nNo exchange order was sent."
            )
        else:
            await update.effective_message.reply_text(
                "Usage: /paper open LONG|SHORT entry stop units [symbol]\n"
                "or /paper close trade_id exit_price"
            )
    except (ValueError, IndexError, TypeError) as exc:
        await update.effective_message.reply_text(f"Paper trade rejected: {exc}")


async def journal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    settings = context.application.bot_data["settings"]
    rows = list_trades(settings.database_target)
    if not rows:
        return await update.effective_message.reply_text("Paper journal is empty. No simulated trades recorded.")
    lines = ["SIMULATED PAPER JOURNAL"]
    for row in rows:
        state = row["status"]
        pnl = f" | Net PnL {row['net_pnl']:.4f}" if row["net_pnl"] is not None else ""
        lines.append(f"#{row['id']} {row['symbol']} {row['side']} {state} | Entry {row['entry']:.4f}{pnl}")
    await update.effective_message.reply_text("\n".join(lines))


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
        "AI: optional dual provider review (requires both API keys)\n"
        "Paper trading: local simulation only\n"
        "Backtest: basic EMA regime simulation\n"
        "Alerts/dashboard/news verification: not implemented yet\n"
        "Live order execution: NOT AVAILABLE BY DESIGN"
    )


async def scanner_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not authorized(update, context):
        return await deny(update)
    if context.args:
        return await update.effective_message.reply_text(
            "Usage: /scanner — scans the top 50 USDT Spot pairs on 15m, 1h and 4h."
        )
    message = await update.effective_message.reply_text(
        "Starting market scan: top 50 USDT Spot pairs × 15m/1h/4h. "
        "Only completed candles are used; this may take some time."
    )
    try:
        client = context.application.bot_data["market"]
        report = await run_market_scan(client, limit=50)
        lines = [
            "RNASAKS MULTI-TIMEFRAME MARKET SCAN",
            f"Requested: {report['requested']} | Scanned: {report['scanned']} | Failed: {report['failed']}",
            "Timeframes: 15m / 1h / 4h | Closed candles only",
            "",
        ]
        for item in report["results"][:12]:
            tf_parts = []
            for interval in ("15m", "1h", "4h"):
                snap = item["timeframes"].get(interval)
                if not snap:
                    tf_parts.append(f"{interval}: n/a")
                    continue
                rsi = "n/a" if snap["rsi"] is None else f"{snap['rsi']:.0f}"
                vol = "n/a" if snap["volume_ratio"] is None else f"{snap['volume_ratio']:.2f}x"
                tf_parts.append(f"{interval} {snap['score']:+d} (RSI {rsi}, Vol {vol})")
            lines.append(
                f"{item['symbol']} | {item['context']} | Score {item['score']:+d}\n"
                + " · ".join(tf_parts)
            )
        if report["failed"]:
            failed_symbols = ", ".join(item["symbol"] for item in report["failures"][:8])
            lines.extend(["", f"Unavailable pairs (sample): {failed_symbols}"])
        lines.extend([
            "",
            "Score is a descriptive indicator summary, not a probability or trade signal.",
            "No buy/sell calls. Verify structure, liquidity, volatility and risk independently.",
        ])
        output = "\n".join(lines)
        await message.edit_text(output[:3900])
        log_event(
            context.application.bot_data["settings"].database_target,
            update.effective_user.id,
            "scanner",
            f"requested={report['requested']};scanned={report['scanned']};failed={report['failed']}",
        )
    except (ValueError, MarketDataError, KeyError, TimeoutError) as exc:
        await message.edit_text(f"Market scan unavailable: {exc}")
    except Exception:
        log.exception("Unexpected market scanner failure")
        await message.edit_text(
            "Market scan failed unexpectedly. No scan result is being reported; check runtime logs."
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
    init_db(settings.database_target)
    app = Application.builder().token(settings.telegram_token).post_init(register_telegram_commands).build()
    app.bot_data["settings"] = settings
    app.bot_data["market"] = BinancePublicClient(settings.binance_base_url, settings.request_timeout)
    handlers = [
        ("start", start), ("help", help_command), ("price", price),
        ("analyze", analyze), ("signal", signal_command), ("risk", risk_command),
        ("budget", budget), ("backtest", backtest_command), ("paper", paper_command),
        ("journal", journal), ("ai", ai_command), ("skills", skills), ("status", status),
        ("scanner", scanner_command),
    ]
    for command, callback in handlers:
        app.add_handler(CommandHandler(command, callback))
    for command in COMMAND_STATUS:
        app.add_handler(CommandHandler(command, planned))
    return app


if __name__ == "__main__":
    build_application().run_polling()
