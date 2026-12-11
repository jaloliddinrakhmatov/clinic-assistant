"""JSON API used by the booking Mini App."""

import re
import uuid
from datetime import UTC, datetime
from typing import Annotated

from aiogram.utils.web_app import WebAppUser
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics import CLIENT_EVENTS, track
from app.booking import BookingError, available_slots, create_booking
from app.config import get_settings
from app.db import get_session
from app.models import Doctor, Service, TelegramUser
from app.notifications import RequestMeta, after_booking
from app.telegram_auth import telegram_user

router = APIRouter(prefix="/api")

Session = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = Annotated[tuple[WebAppUser, str | None], Depends(telegram_user)]

WEEKDAYS = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]
MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]


async def ensure_user(session: AsyncSession, current: tuple[WebAppUser, str | None]) -> int:
    """Users who open the Mini App from the menu button may never have pressed /start."""
    tg, start_param = current
    if await session.get(TelegramUser, tg.id) is None:
        session.add(
            TelegramUser(
                id=tg.id,
                first_name=tg.first_name or "",
                username=tg.username,
                language_code=tg.language_code,
                source=start_param or "organic",
            )
        )
        await session.commit()
    return tg.id


@router.get("/services")
async def list_services(session: Session) -> list[dict]:
    services = (
        await session.scalars(select(Service).options(selectinload(Service.doctors)).order_by(Service.id))
    ).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "description": s.description,
            "price": s.price,
            "duration_minutes": s.duration_minutes,
            "doctors": [{"id": d.id, "full_name": d.full_name, "specialty": d.specialty} for d in s.doctors],
        }
        for s in services
    ]


@router.get("/doctors/{doctor_id}/slots")
async def doctor_slots(doctor_id: int, session: Session) -> list[dict]:
    doctor = await session.get(Doctor, doctor_id)
    if doctor is None:
        raise HTTPException(404, "Doctor not found")
    tz = get_settings().tz
    days: dict[str, dict] = {}
    for slot in await available_slots(session, doctor):
        local = slot.astimezone(tz)
        key = local.date().isoformat()
        day = days.setdefault(
            key,
            {"date": key, "label": f"{WEEKDAYS[local.weekday()]}, {local.day}-{MONTHS[local.month - 1]}", "times": []},
        )
        day["times"].append({"start_at": slot.isoformat(), "label": local.strftime("%H:%M")})
    return list(days.values())


class EventIn(BaseModel):
    name: str
    properties: dict = Field(default_factory=dict)


@router.post("/events", status_code=204)
async def record_event(event: EventIn, session: Session, current: CurrentUser) -> None:
    if event.name not in CLIENT_EVENTS:
        raise HTTPException(400, "Unknown event")
    user_id = await ensure_user(session, current)
    await track(session, user_id, event.name, dict(list(event.properties.items())[:10]))


class BookingIn(BaseModel):
    doctor_id: int
    start_at: datetime
    patient_name: str = Field(min_length=2, max_length=80)
    phone: str
    comment: str = Field(default="", max_length=500)
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()), max_length=64)
    fbp: str | None = Field(default=None, max_length=200)
    fbc: str | None = Field(default=None, max_length=200)

    @field_validator("phone")
    @classmethod
    def uzbek_phone(cls, value: str) -> str:
        digits = re.sub(r"\D", "", value)
        if len(digits) == 9:
            digits = "998" + digits
        if not re.fullmatch(r"998\d{9}", digits):
            raise ValueError("Telefon raqamini +998 XX XXX XX XX ko'rinishida kiriting")
        return f"+{digits}"


@router.post("/bookings", status_code=201)
async def book(
    payload: BookingIn,
    request: Request,
    background: BackgroundTasks,
    session: Session,
    current: CurrentUser,
) -> dict:
    user_id = await ensure_user(session, current)
    start_at = payload.start_at if payload.start_at.tzinfo else payload.start_at.replace(tzinfo=UTC)
    try:
        booking = await create_booking(
            session,
            user_id=user_id,
            doctor_id=payload.doctor_id,
            start_at=start_at,
            patient_name=payload.patient_name,
            phone=payload.phone,
            comment=payload.comment,
            event_id=payload.event_id,
        )
    except BookingError as exc:
        raise HTTPException(409, str(exc)) from exc

    await track(session, user_id, "booking_created", {"booking_id": booking.id, "service": booking.service.name})

    forwarded = request.headers.get("x-forwarded-for", "")
    meta = RequestMeta(
        client_ip=forwarded.split(",")[0].strip() or (request.client.host if request.client else None),
        user_agent=request.headers.get("user-agent"),
        fbp=payload.fbp,
        fbc=payload.fbc,
    )
    background.add_task(after_booking, booking.id, meta, request.app.state.bot)

    local = booking.start_at.astimezone(get_settings().tz)
    return {
        "id": booking.id,
        "event_id": booking.event_id,
        "service": booking.service.name,
        "price": booking.service.price,
        "currency": get_settings().currency,
        "doctor": booking.doctor.full_name,
        "date": local.strftime("%d.%m.%Y"),
        "time": local.strftime("%H:%M"),
    }
