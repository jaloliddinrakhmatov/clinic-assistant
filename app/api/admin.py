"""Admin dashboard: conversion funnel, campaign sources, bookings and integration health."""

import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics import funnel_report
from app.booking import as_utc
from app.config import get_settings
from app.db import get_session
from app.models import Booking, IntegrationLog

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
security = HTTPBasic()


def require_admin(credentials: Annotated[HTTPBasicCredentials, Depends(security)]) -> str:
    settings = get_settings()
    ok_user = secrets.compare_digest(credentials.username.encode(), settings.admin_username.encode())
    ok_pass = secrets.compare_digest(credentials.password.encode(), settings.admin_password.encode())
    if not (ok_user and ok_pass):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, headers={"WWW-Authenticate": "Basic"})
    return credentials.username


def llm_label(settings) -> str:
    if settings.llm_provider == "anthropic":
        return f"LLM: Claude ({settings.anthropic_model})"
    if settings.llm_provider == "openai_compatible":
        return f"LLM: {settings.llm_model}"
    return "LLM"


@router.get("/admin", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    _: Annotated[str, Depends(require_admin)],
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    source: str | None = None,
) -> HTMLResponse:
    settings = get_settings()
    since = datetime.now(UTC) - timedelta(days=days)
    funnel, sources = await funnel_report(session, since, source or None)

    bookings = (
        await session.scalars(
            select(Booking)
            .options(selectinload(Booking.doctor), selectinload(Booking.service))
            .order_by(Booking.created_at.desc())
            .limit(20)
        )
    ).all()
    logs = (await session.scalars(select(IntegrationLog).order_by(IntegrationLog.id.desc()).limit(20))).all()

    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "settings": settings,
            "days": days,
            "source": source or "",
            "funnel": funnel,
            "sources": sources,
            "bookings": bookings,
            "logs": logs,
            "local": lambda dt: as_utc(dt).astimezone(settings.tz).strftime("%d.%m %H:%M"),
            "integrations": {
                "Telegram bot": settings.telegram_enabled,
                llm_label(settings): settings.llm_enabled,
                "Meta Pixel": bool(settings.meta_pixel_id),
                "Meta Conversions API": settings.meta_capi_enabled,
                "Google Tag Manager": bool(settings.gtm_id),
                "Odoo CRM": settings.odoo_enabled,
                "n8n webhook": bool(settings.automation_webhook_url),
            },
        },
    )
