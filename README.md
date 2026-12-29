# RNASAKS AI TRADING BOT

**Telegram-operated, analysis-only crypto market assistant.**

> Safety boundary: this project is designed for market-data analysis and simulated/paper workflows only. It must never place, modify, or cancel exchange orders, transfer funds, or request withdrawal permissions.

## Current status

This is the initial foundation release. Implemented now:
- Telegram polling bot with user-ID allowlist
- Public Binance Spot ticker and OHLCV retrieval
- RSI, MACD, EMA 20/50/200, ATR and volume context
- Descriptive multi-timeframe analysis (5m, 15m, 1h, 4h, 1d)
- Risk-per-trade position-size calculator (educational calculation only)
- SQLite event log and skill registry
- Basic automated tests

Not implemented yet: Claude/OpenAI dual review, news verification, historical backtesting, paper-trade lifecycle, scheduled alerts, premium dashboard, and Pelosi public-disclosure research. These are planned milestones, not working features.

## Requirements

- Python 3.11+
- Telegram bot token from BotFather
- Termux or another Python environment
- Internet access

## Termux setup

```bash
pkg update && pkg upgrade -y
pkg install python git -y
git clone https://github.com/Rnasaks/RNASAKS-TRADING-BOT.git
cd RNASAKS-TRADING-BOT
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
nano .env
python bot.py
```

Set `TELEGRAM_BOT_TOKEN` and your numeric Telegram account ID in `TELEGRAM_ALLOWED_USER_IDS`. Keep the allowlist private. Never commit `.env`.

## Telegram commands

Available now: `/start`, `/help`, `/price`, `/analyze [timeframe]`, `/signal`, `/risk`, `/budget capital risk_pct stop_pct`, `/skills`, `/status`.

Planned commands are listed in the bot but report as unavailable until implemented. The bot does not issue buy/sell instructions.

## Configuration

See `.env.example`. Binance public endpoints are used without API keys. Do not add Binance trading credentials to this project.

## Safety architecture

- No exchange order endpoints or broker execution code
- No API-key, secret-key, seed phrase or withdrawal handling
- Telegram user allowlist; deny access when no IDs are configured
- AI/news content, when added, must be treated as untrusted input
- Analysis is descriptive and can be wrong; verify data freshness and calculations
- Paper trading, when implemented, must remain simulated and clearly labelled

## License

No license has been selected yet. All rights remain with the repository owner unless a license is added.
