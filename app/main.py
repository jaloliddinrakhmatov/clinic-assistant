"""FastAPI application: Mini App, its API, the Telegram webhook and the admin dashboard."""

import asyncio
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api import admin, webapp
from app.bot import configure_bot, create_bot, dispatcher
from app.config import get_settings
from app.db import SessionLocal, init_db
from app.seed import seed_demo_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("clinic")

BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=BASE_DIR / "templates")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await init_db()
    async with SessionLocal() as session:
        await seed_demo_data(session)

    app.state.bot = None
    app.state.dispatcher = dispatcher
    polling_task = None

    if settings.telegram_enabled:
        bot = create_bot()
        app.state.bot = bot
        try:
            await configure_bot(bot)
            if settings.telegram_mode == "polling":
                await bot.delete_webhook(drop_pending_updates=False)
                polling_task = asyncio.create_task(app.state.dispatcher.start_polling(bot, handle_signals=False))
                log.info("Telegram bot started in polling mode")
            else:
                await bot.set_webhook(
                    f"{settings.public_url.rstrip('/')}/telegram/webhook",
                    secret_token=settings.webhook_secret,
                    allowed_updates=app.state.dispatcher.resolve_used_update_types(),
                )
                log.info("Telegram webhook set to %s/telegram/webhook", settings.public_url)
        except Exception:
            log.exception("Telegram setup failed; the web app keeps running without the bot")
    else:
        log.warning("TELEGRAM_BOT_TOKEN is empty: running without the bot")

    yield

    if polling_task:
        await app.state.dispatcher.stop_polling()
        polling_task.cancel()
        with suppress(asyncio.CancelledError):
            await polling_task
    if app.state.bot:
        await app.state.bot.session.close()


app = FastAPI(title=get_settings().app_name, lifespan=lifespan)
app.include_router(webapp.router)
app.include_router(admin.router)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/webapp", response_class=HTMLResponse)
async def webapp_page(request: Request) -> HTMLResponse:
    settings = get_settings()
    return templates.TemplateResponse(
        request,
        "webapp.html",
        {
            "clinic_name": settings.clinic_name,
            "meta_pixel_id": settings.meta_pixel_id,
            "gtm_id": settings.gtm_id,
            "currency": settings.currency,
        },
    )


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(default=""),
) -> dict:
    settings = get_settings()
    bot = request.app.state.bot
    if bot is None:
        raise HTTPException(503, "Bot is not configured")
    if not secrets.compare_digest(x_telegram_bot_api_secret_token.encode(), settings.webhook_secret.encode()):
        raise HTTPException(403, "Bad secret token")
    update = Update.model_validate(await request.json(), context={"bot": bot})
    await request.app.state.dispatcher.feed_update(bot, update)
    return {"ok": True}
