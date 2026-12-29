# RNASAKS AI TRADING BOT

**Telegram-operated, analysis-only crypto market assistant.**

> Safety boundary: public Binance market data, local calculations, optional AI commentary and simulated paper trading only. The project must never place, modify, or cancel exchange orders, transfer funds, or request withdrawal permissions.

## Implemented in the current foundation

- Telegram polling bot with fail-closed numeric user-ID allowlist
- Binance Spot public ticker and OHLCV retrieval (5m, 15m, 1h, 4h, 1d)
- RSI(14), MACD, EMA 20/50/200, ATR(14), volume average and forming-candle flag
- Position-size arithmetic with a configurable maximum risk ceiling
- Optional independent OpenAI + Anthropic review of the same structured snapshot
- EMA regime historical simulation with fee and slippage assumptions
- Local SQLite simulated paper-trade journal with risk validation and estimated fees
- Eleven-skill registry with explicit implemented/planned statuses
- GitHub Actions compile and pytest workflow

## Not implemented yet

Automated market scanner, source-verified news feed, conditional entry/exit scenario builder, scheduled Telegram alerts, premium dashboard, drawdown analytics, advanced walk-forward/backtest statistics, and separate US Congress public-disclosure research (Trader Pelosi). These are roadmap items, not active features.

## 24/7 cloud deployment (Railway)

This repository includes a Dockerfile and Procfile for running the Telegram polling worker as a long-lived service.

1. Rotate the Telegram bot token in BotFather first if an earlier token was ever committed to this repository. Do not reuse an exposed token.
2. Sign in to Railway and create a new project from this GitHub repository.
3. Deploy it as a worker/service using the repository Dockerfile. Keep exactly one active polling worker for this bot token.
4. Add these variables in the Railway service Variables panel:
   - `TELEGRAM_BOT_TOKEN`: the newly rotated token (secret)
   - `TELEGRAM_ALLOWED_USER_IDS`: your numeric Telegram user ID(s), comma-separated
   - `DATABASE_PATH`: `/app/data/rnasaks.sqlite3`
   - `BINANCE_BASE_URL`: `https://api.binance.com`
   - `DEFAULT_SYMBOL`: `BTCUSDT`
   - `DEFAULT_TIMEFRAME`: `1h`
   - `REQUEST_TIMEOUT_SECONDS`: `12`
   - `DEFAULT_ACCOUNT_CAPITAL`: `10000`
   - `DEFAULT_RISK_PERCENT`: `0.5`
   - `MAX_RISK_PERCENT`: `1.0`
   - Optional: `OPENAI_API_KEY`, `OPENAI_MODEL`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`
5. Attach a Railway Volume mounted at `/app/data` so the SQLite paper-trade journal survives redeploys and restarts.
6. Use a paid always-on plan for continuous operation; free services may sleep or stop when their usage allowance is exhausted.
7. Check deployment logs, then send `/start` to the bot in Telegram.

Do not run a second copy of this bot with the same token while the Railway worker is polling. If another host currently polls the token, stop that worker before starting Railway. Never add Binance trading API keys; this bot is analysis-only.

Railway billing and plan details can change; check the current Railway pricing page before enabling paid service: https://railway.com/pricing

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

Set `TELEGRAM_BOT_TOKEN` and your numeric Telegram account ID in `TELEGRAM_ALLOWED_USER_IDS`. The bot denies all access when the allowlist is empty. Never share the token in chat or commit `.env`.

## Telegram commands

- `/start`, `/help`, `/status`, `/skills`
- `/price [BTCUSDT]`
- `/analyze [5m|15m|1h|4h|1d]`
- `/ai [timeframe]` — requires both OpenAI and Anthropic API keys
- `/risk`
- `/budget capital risk_pct entry_price stop_price`
- `/backtest [timeframe] [fastEMA] [slowEMA]`
- `/paper open LONG|SHORT entry stop units [symbol]`
- `/paper close trade_id exit_price`
- `/journal`
- `/signal` — explains the no-trade-signal policy

Roadmap commands: `/news`, `/entry`, `/exit`, `/alerts`, `/settings`.

## Configuration

See `.env.example`. Binance public endpoints are used without API keys. Optional AI keys are only for analysis text generation. Do not add Binance trading credentials, private keys, seed phrases, withdrawal credentials or broker credentials.

## Safety architecture

- No exchange order endpoints, broker execution, transfers or withdrawals
- No exchange API credentials are supported or required
- Telegram allowlist; deny access if no IDs are configured
- AI outputs are opinions, not verified facts or consensus signals
- Paper trades are local simulations and never reach an exchange
- Backtest results are historical simulations, not forecasts
- Analysis is descriptive and can be wrong; independently verify data and risk

## License

No license has been selected. All rights remain with the repository owner unless a license is added.
