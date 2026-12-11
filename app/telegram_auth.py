"""Check that Mini App requests really come from Telegram.

Telegram signs the Mini App's `initData` with the bot token. Verifying that
signature on the server means nobody can book or send events as another user.
"""

import time

from aiogram.utils.web_app import WebAppInitData, WebAppUser, safe_parse_webapp_init_data
from fastapi import Header, HTTPException, status

from app.config import get_settings

DEV_USER = WebAppUser(id=1, first_name="Dev")


def verify_init_data(init_data: str, *, now: float | None = None) -> WebAppInitData:
    settings = get_settings()
    try:
        data = safe_parse_webapp_init_data(settings.telegram_bot_token, init_data)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid Telegram init data") from exc

    age = (now or time.time()) - data.auth_date.timestamp()
    if age > settings.init_data_max_age_seconds:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Telegram session expired, reopen the app")
    if data.user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No user in init data")
    return data


async def telegram_user(x_telegram_init_data: str = Header(default="")) -> tuple[WebAppUser, str | None]:
    """FastAPI dependency: the verified Telegram user and the Mini App start parameter."""
    if not x_telegram_init_data:
        if get_settings().dev_allow_browser:
            return DEV_USER, "dev"
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Open this page from the Telegram bot")
    data = verify_init_data(x_telegram_init_data)
    return data.user, data.start_param
