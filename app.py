"""Vercel ASGI entrypoint for Telegram webhook delivery."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets

from fastapi import FastAPI, HTTPException, Request
from telegram import Update

from bot import build_application

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("rnasaks.webhook")

app = FastAPI(title="RNASAKS AI Trading Bot", docs_url=None, redoc_url=None)
_telegram_app = None
_app_lock = asyncio.Lock()
_MAX_BODY_BYTES = 1_048_576


@app.get("/")
async def root() -> dict:
    return {"service": "RNASAKS AI TRADING BOT", "mode": "STRICT ANALYSIS-ONLY"}


@app.get("/healthz")
async def health() -> dict:
    return {"ok": True, "service": "rnasaks-telegram-webhook"}


@app.post("/api/webhook")
async def telegram_webhook(request: Request) -> dict:
    global _telegram_app

    expected_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not expected_secret:
        raise HTTPException(status_code=503, detail="Webhook secret is not configured")
    supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secrets.compare_digest(supplied_secret, expected_secret):
        raise HTTPException(status_code=403, detail="Forbidden")

    if not os.getenv("DATABASE_URL", "").strip():
        raise HTTPException(status_code=503, detail="Persistent DATABASE_URL is required")
    if not os.getenv("TELEGRAM_BOT_TOKEN", "").strip():
        raise HTTPException(status_code=503, detail="Bot token is not configured")
    if not os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").strip():
        raise HTTPException(status_code=503, detail="Telegram allowlist is not configured")

    body = await request.body()
    if len(body) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Request body too large")
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Invalid JSON")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid Telegram update payload")

    try:
        async with _app_lock:
            if _telegram_app is None:
                _telegram_app = build_application()
                await _telegram_app.initialize()
                await _telegram_app.start()

        update = Update.de_json(payload, _telegram_app.bot)
        if update is None:
            raise HTTPException(status_code=400, detail="Invalid Telegram update")
        await _telegram_app.process_update(update)
        return {"ok": True}
    except HTTPException:
        raise
    except Exception:
        log.exception("Telegram webhook processing failed")
        raise HTTPException(status_code=500, detail="Webhook processing failed")
