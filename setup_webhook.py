"""Register the Telegram webhook using secrets supplied via environment variables."""
from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv\nfrom telegram import Bot\n\nload_dotenv()


async def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    base_url = (sys.argv[1] if len(sys.argv) > 1 else os.getenv("VERCEL_DEPLOYMENT_URL", "")).strip().rstrip("/")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is required in the environment.")
    if not secret:
        raise SystemExit("TELEGRAM_WEBHOOK_SECRET is required in the environment.")
    if not base_url.startswith("https://"):
        raise SystemExit("Pass the HTTPS Vercel deployment URL as the first argument.")
    if not all(ch.isalnum() or ch in "_-" for ch in secret) or not 1 <= len(secret) <= 256:
        raise SystemExit("TELEGRAM_WEBHOOK_SECRET must be 1-256 characters using A-Z, a-z, 0-9, _ or -.")

    webhook_url = f"{base_url}/api/webhook"
    async with Bot(token) as bot:
        await bot.set_webhook(
            url=webhook_url,
            secret_token=secret,
            allowed_updates=["message"],
            drop_pending_updates=False,
        )
        info = await bot.get_webhook_info()
        if info.url != webhook_url:
            raise RuntimeError("Telegram did not confirm the expected webhook URL.")
        print(f"Webhook registered and verified: {webhook_url}")
        print(f"Pending updates: {info.pending_update_count}")


if __name__ == "__main__":
    asyncio.run(main())
