"""Everything that happens after a booking is saved.

Runs in the background so the patient gets an instant answer. Each integration is
independent: one failing (say, Odoo is down) never stops the others, and every
result is written to integration_logs for the admin dashboard.
"""

import html
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.booking import as_utc
from app.config import get_settings
from app.db import SessionLocal
from app.i18n import DEMO_NOTE, cat, lang_or_default, t
from app.integrations import meta_capi, odoo, webhook
from app.models import Booking, IntegrationLog, TelegramUser

log = logging.getLogger(__name__)


@dataclass
class RequestMeta:
    """Browser details Meta uses to match the event to an ad click."""

    client_ip: str | None = None
    user_agent: str | None = None
    fbp: str | None = None
    fbc: str | None = None


def format_price(amount: int) -> str:
    return f"{amount:,}".replace(",", " ")


def confirmation_text(booking: Booking, lang: str | None = "uz") -> str:
    lang = lang_or_default(lang)
    when = as_utc(booking.start_at).astimezone(get_settings().tz)
    doctor = f"{cat(booking.doctor.full_name, lang)} ({booking.doctor.specialty})"
    text = t(
        "confirmation",
        lang,
        service=html.escape(cat(booking.service.name, lang)),
        doctor=html.escape(doctor),
        date=f"{when:%d.%m.%Y}",
        time=f"{when:%H:%M}",
        price=format_price(booking.service.price),
    )
    return f"{text}\n\n{DEMO_NOTE[lang]}"


def cancel_alert_text(booking: Booking) -> str:
    when = as_utc(booking.start_at).astimezone(get_settings().tz)
    return (
        "❌ <b>Qabul bekor qilindi</b>\n"
        f"{html.escape(booking.patient_name)}, {html.escape(booking.phone)}\n"
        f"{html.escape(booking.service.name)} — {when:%d.%m.%Y %H:%M}"
    )


def admin_alert_text(booking: Booking, source: str) -> str:
    when = as_utc(booking.start_at).astimezone(get_settings().tz)
    return (
        "🆕 <b>Yangi qabul</b>\n"
        f"{html.escape(booking.patient_name)}, {html.escape(booking.phone)}\n"
        f"{html.escape(booking.service.name)} — {html.escape(booking.doctor.full_name)}\n"
        f"{when:%d.%m.%Y %H:%M} · manba: {html.escape(source)}"
        + (f"\nIzoh: {html.escape(booking.comment)}" if booking.comment else "")
    )


async def after_booking(booking_id: int, meta: RequestMeta, bot: Bot | None, *, notify_user: bool = True) -> None:
    """notify_user=False when the chat flow has already shown the patient the confirmation."""
    settings = get_settings()
    async with SessionLocal() as session:
        booking = await session.scalar(
            select(Booking)
            .options(selectinload(Booking.doctor), selectinload(Booking.service))
            .where(Booking.id == booking_id)
        )
        user = await session.get(TelegramUser, booking.user_id)
        source = user.source if user else "organic"

        tasks: list[tuple[str, Callable[[], Awaitable[object]]]] = []
        if bot is not None:
            if notify_user:
                text = confirmation_text(booking, user.language if user else None)
                tasks.append(("telegram", lambda: bot.send_message(booking.user_id, text)))
            if settings.admin_chat_id:
                alert = admin_alert_text(booking, source)
                tasks.append(("telegram_admin", lambda: bot.send_message(settings.admin_chat_id, alert)))
        if settings.meta_capi_enabled:
            event = meta_capi.build_schedule_event(
                booking, client_ip=meta.client_ip, user_agent=meta.user_agent, fbp=meta.fbp, fbc=meta.fbc
            )
            tasks.append(("meta_capi", lambda: meta_capi.send_events([event])))
        if settings.odoo_enabled:
            tasks.append(("odoo", lambda: odoo.create_lead(booking, source)))
        if settings.automation_webhook_url:
            tasks.append(("webhook", lambda: webhook.send_booking(booking, source)))

        for name, run in tasks:
            try:
                result = await run()
                detail = str(result)[:500] if name in {"meta_capi", "odoo", "webhook"} else "sent"
                session.add(IntegrationLog(integration=name, booking_id=booking.id, ok=True, detail=detail))
            except Exception as exc:
                log.exception("%s failed for booking %s", name, booking.id)
                session.add(IntegrationLog(integration=name, booking_id=booking.id, ok=False, detail=repr(exc)[:500]))
        await session.commit()
