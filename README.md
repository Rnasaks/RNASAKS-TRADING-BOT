# RNASAKS AI TRADING BOT

**Telegram-operated, strict analysis-only crypto market assistant.**

> Safety boundary: Binance public market data, local calculations, optional AI commentary and simulated paper trading only. The project must never place, modify, or cancel exchange orders, transfer funds, or request withdrawal permissions.

## Current features

- Telegram commands with fail-closed numeric user-ID allowlist
- Binance Spot public ticker and OHLCV retrieval (5m, 15m, 1h, 4h, 1d)
- RSI(14), MACD, EMA 20/50/200, ATR(14), volume average and forming-candle flag
- Position-size arithmetic with a configurable maximum risk ceiling
- Optional independent OpenAI + Anthropic review of the same structured snapshot
- EMA regime historical simulation with fee and slippage assumptions
- Simulated paper-trade journal with risk validation and estimated fees
- SQLite for local development; Postgres for persistent cloud storage
- Vercel-compatible FastAPI Telegram webhook with Telegram secret-header verification
- Eleven-skill registry with explicit implemented/planned statuses
- GitHub Actions compile and pytest workflow

## Vercel deployment (Webhook mode)

Vercel runs request-driven Functions, not a permanent Telegram polling worker. This repository's Vercel entrypoint is `app.py`; Telegram sends updates to `/api/webhook`. Do not run `python bot.py` (polling) while the webhook is active.

### 1. Prepare credentials safely

1. If an earlier Telegram token was ever committed to the public repository, revoke it with BotFather and create a new token. Do not reuse the exposed token.
2. Do not paste tokens or database connection strings into ChatGPT or commit them to Git.
3. Create a random webhook secret (32+ characters; only letters, numbers, underscore and hyphen), for example with `python -c "import secrets; print(secrets.token_urlsafe(32).replace('-', '_'))"`.
4. Keep the new bot token, webhook secret and database URL private.

### 2. Create a free persistent Postgres database

Create a Neon Free project at https://neon.com/ and copy its Postgres connection string. Neon Free currently includes monthly compute and storage allowances; the database scales to zero when idle and wakes on the next request. If free quotas are exhausted, database requests can be suspended until the next monthly period. Check current limits at https://neon.com/docs/introduction/plans.

### 3. Deploy this GitHub branch to Vercel

Connect the repository `Rnasaks/RNASAKS-TRADING-BOT` to a Vercel project and deploy branch `vercel-webhook-migration` as a preview first. Vercel detects the FastAPI Python entrypoint. Do not deploy to production until preview checks pass.

### 4. Configure Vercel Environment Variables

Set the following for **Preview** first (and Production only after validation):

- `TELEGRAM_BOT_TOKEN`: newly rotated BotFather token (Sensitive)
- `TELEGRAM_ALLOWED_USER_IDS`: your numeric Telegram user ID(s), comma-separated
- `TELEGRAM_WEBHOOK_SECRET`: random 32+ character secret (Sensitive)
- `DATABASE_URL`: Neon Postgres connection string (Sensitive)
- `BINANCE_BASE_URL`: `https://api.binance.com`
- `DEFAULT_SYMBOL`: `BTCUSDT`
- `DEFAULT_TIMEFRAME`: `1h`
- `REQUEST_TIMEOUT_SECONDS`: `12`
- `DEFAULT_ACCOUNT_CAPITAL`: `10000`
- `DEFAULT_RISK_PERCENT`: `0.5`
- `MAX_RISK_PERCENT`: `1.0`
- Optional AI review: `OPENAI_API_KEY`, `OPENAI_MODEL`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`

Never configure Binance trading API keys. They are not needed or supported.

### 5. Verify the preview before enabling Telegram delivery

- Open `https://YOUR-PREVIEW-URL/healthz`; expected response is JSON with `"ok": true`.
- Confirm Vercel build and runtime logs have no errors.
- Ensure the existing polling worker for this same bot token is stopped.
- Set the webhook once from a trusted local machine where `TELEGRAM_BOT_TOKEN` and `TELEGRAM_WEBHOOK_SECRET` are available as environment variables (or in a private, uncommitted `.env` file):
  `python setup_webhook.py https://YOUR-PREVIEW-URL`
- The setup script verifies Telegram's configured webhook URL without printing the token.
- Send `/start`, then test `/price BTCUSDT`, `/analyze 1h`, `/budget 10000 0.5 100 99`, and the paper journal commands.

If you later promote a different deployment URL, run the setup script again with the new URL. Keep only one active webhook destination for this bot token.

## Local polling development

For local development, install dependencies, copy `.env.example` to `.env`, set the new bot token and your numeric Telegram user ID, then run:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python bot.py
```

Local development uses SQLite via `DATABASE_PATH`. If `DATABASE_URL` is set, Postgres is used instead.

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

## Not implemented yet

Source-verified news feed, conditional entry/exit scenario builder, scheduled Telegram alerts, premium dashboard, drawdown analytics, advanced walk-forward/backtest statistics, and separate US Congress public-disclosure research (Trader Pelosi). These are roadmap items, not active features. The scanner is an initial indicator-based release; swing-structure, BOS/CHoCH and liquidity-sweep detection are not included yet.

## Security and operational constraints

- No exchange order endpoints, broker execution, transfers or withdrawals
- No exchange API credentials are supported or required
- Telegram allowlist; deny access if no IDs are configured
- Telegram webhook requests are checked against the configured secret header
- Vercel local filesystem is not durable; cloud paper-trade and event records require Postgres `DATABASE_URL`
- AI outputs are opinions, not verified facts or consensus signals
- Paper trades are simulations and never reach an exchange
- Backtest results are historical simulations, not forecasts
- Vercel Hobby Functions have finite execution limits and usage allowances; this is not a permanent background worker or a 24/7 uptime guarantee
- Do not run polling and webhook modes at the same time for one bot token

## License

No license has been selected. All rights remain with the repository owner unless a license is added.
