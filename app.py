"""Vercel ASGI entrypoint for Telegram webhook delivery."""
from __future__ import annotations

import json
import logging
import os
import re
import secrets

from fastapi import FastAPI, HTTPException, Request
from telegram import Update

from bot import build_application
from config import load_settings
from storage import claim_update, init_db, release_update

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("rnasaks.webhook")

app = FastAPI(title="RNASAKS AI Trading Bot", docs_url=None, redoc_url=None)
_MAX_BODY_BYTES = 1_048_576
_SECRET_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,256}$")


@app.get("/")
async def root() -> dict:
    return {"service": "RNASAKS AI TRADING BOT", "mode": "STRICT ANALYSIS-ONLY"}


@app.get("/healthz")
async def health() -> dict:
    return {"ok": True, "service": "rnasaks-telegram-webhook"}


@app.get("/healthz/db")
async def database_health() -> dict:
    """Verify PostgreSQL connectivity and initialize required tables."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    try:
        settings = load_settings()
        init_db(settings.database_target)
        return {"ok": True, "database": "connected"}
    except Exception:
        log.exception("Database health check failed")
        raise HTTPException(status_code=503, detail="Database connection failed")


@app.post("/api/webhook")
async def telegram_webhook(request: Request) -> dict:
    expected_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not _SECRET_PATTERN.fullmatch(expected_secret):
        raise HTTPException(status_code=503, detail="Webhook secret is missing or invalid")
    supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not secrets.compare_digest(supplied_secret, expected_secret):
        raise HTTPException(status_code=403, detail="Forbidden")

    if not os.getenv("DATABASE_URL", "").strip():
        raise HTTPException(status_code=503, detail="Persistent DATABASE_URL is required")
    if not os.getenv("TELEGRAM_BOT_TOKEN", "").strip():
        raise HTTPException(status_code=503, detail="Bot token is not configured")
    if not os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").strip():
        raise HTTPException(status_code=503, detail="Telegram allowlist is not configured")

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Request body too large")
    body = await request.body()
    if len(body) > _MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Request body too large")
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Invalid JSON")
    if not isinstance(payload, dict) or not isinstance(payload.get("update_id"), int):
        raise HTTPException(status_code=400, detail="Invalid Telegram update payload")

    settings = load_settings()
    update_id = payload["update_id"]
    try:
        if not claim_update(settings.database_target, update_id):
            return {"ok": True, "duplicate": True}
    except Exception:
        log.exception("Could not claim Telegram update in persistent storage")
        raise HTTPException(status_code=503, detail="Persistent storage unavailable")

    telegram_app = None
    initialized = False
    started = False
    try:
        telegram_app = build_application()
        await telegram_app.initialize()
        initialized = True
        await telegram_app.start()
        started = True
        update = Update.de_json(payload, telegram_app.bot)
        if update is None:
            raise ValueError("Telegram update could not be parsed")
        await telegram_app.process_update(update)
        return {"ok": True}
    except Exception:
        release_update(settings.database_target, update_id)
        log.exception("Telegram webhook processing failed")
        raise HTTPException(status_code=500, detail="Webhook processing failed")
    finally:
        if telegram_app is not None:
            if started:
                try:
                    await telegram_app.stop()
                except Exception:
                    log.exception("Telegram application stop failed")
            if initialized:
                try:
                    await telegram_app.shutdown()
                except Exception:
                    log.exception("Telegram application shutdown failed")
