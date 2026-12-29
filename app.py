"""Vercel ASGI entrypoint for Telegram webhook delivery."""
from __future__ import annotations

import json
import logging
import os
import re
import secrets

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from telegram import Bot, Update, MenuButtonCommands

from bot import build_application, BOT_COMMANDS
from config import load_settings
from storage import claim_update, init_db, release_update

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("rnasaks.webhook")

app = FastAPI(title="RNASAKS AI Trading Bot", docs_url=None, redoc_url=None)
_MAX_BODY_BYTES = 1_048_576
_SECRET_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
_PRODUCTION_WEBHOOK_URL = "https://rnasaks-trading-bot.vercel.app/api/webhook"


@app.get("/")
async def root() -> dict:
    return {"service": "RNASAKS AI TRADING BOT", "mode": "STRICT ANALYSIS-ONLY"}


@app.get("/setup", response_class=HTMLResponse)
async def webhook_setup_page() -> str:
    """Small same-origin form; the setup secret is sent only in a request header."""
    return """<!doctype html>
<html lang="en"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RNASAKS Telegram Setup</title>
<style>
body{font:16px system-ui;max-width:520px;margin:40px auto;padding:0 18px}
input,button{box-sizing:border-box;width:100%;padding:14px;margin:10px 0}
button{background:#111;color:white;border:0;border-radius:8px}
pre{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
<h2>Telegram Webhook Setup</h2>
<p>Enter the TELEGRAM_WEBHOOK_SECRET saved in Vercel. It is sent in a secure request header, not in the URL.</p>
<form id="f"><input id="s" type="password" autocomplete="off" required placeholder="Webhook setup secret">
<button>Register and verify webhook</button></form>
<pre id="out" aria-live="polite"></pre>
<script>
document.getElementById('f').addEventListener('submit',async e=>{
 e.preventDefault();
 const out=document.getElementById('out');
 out.textContent='Registering…';
 try{
  const r=await fetch('/api/register-webhook',{method:'POST',headers:{'X-Webhook-Setup-Key':document.getElementById('s').value}});
  const data=await r.json();
  out.textContent=JSON.stringify(data,null,2);
 }catch(err){out.textContent='Request failed. Check the deployment and try again.';}
});
</script></html>"""


@app.post("/api/register-webhook")
async def register_telegram_webhook(request: Request) -> dict:
    """Register and verify Telegram's webhook using server-side environment secrets."""
    expected_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    supplied_secret = request.headers.get("X-Webhook-Setup-Key", "")
    if not _SECRET_PATTERN.fullmatch(expected_secret):
        raise HTTPException(status_code=503, detail="Webhook secret is missing or invalid")
    if not secrets.compare_digest(supplied_secret, expected_secret):
        raise HTTPException(status_code=403, detail="Forbidden")

    settings = load_settings()
    if not settings.telegram_token:
        raise HTTPException(status_code=503, detail="Bot token is not configured")
    if not settings.allowed_user_ids:
        raise HTTPException(status_code=503, detail="Telegram allowlist is not configured")
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Persistent DATABASE_URL is required")

    try:
        init_db(settings.database_target)
        async with Bot(settings.telegram_token) as telegram_bot:
            await telegram_bot.set_my_commands(BOT_COMMANDS)
            await telegram_bot.set_chat_menu_button(menu_button=MenuButtonCommands())
            await telegram_bot.set_webhook(
                url=_PRODUCTION_WEBHOOK_URL,
                secret_token=expected_secret,
                allowed_updates=["message"],
                drop_pending_updates=False,
            )
            info = await telegram_bot.get_webhook_info()
        if info.url != _PRODUCTION_WEBHOOK_URL:
            raise RuntimeError("Telegram did not confirm the expected webhook URL")
        return {
            "ok": True,
            "webhook": "registered_and_verified",
            "url": _PRODUCTION_WEBHOOK_URL,
            "pending_updates": info.pending_update_count,
        }
    except Exception:
        log.exception("Telegram webhook registration failed")
        raise HTTPException(status_code=502, detail="Telegram webhook registration failed; check runtime logs")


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
