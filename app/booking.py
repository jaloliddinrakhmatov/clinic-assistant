"""Appointment slots and booking rules.

All times are stored in UTC and shown to patients in the clinic's timezone.
"""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Booking, Doctor, Service

BOOKING_WINDOW_DAYS = 7
MIN_LEAD_MINUTES = 60  # cannot book a slot that starts in less than an hour


class BookingError(Exception):
    """A booking request that cannot be accepted, with a message for the patient."""


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as the UTC we stored."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def generate_slots(
    doctor: Doctor,
    duration_minutes: int,
    now: datetime,
    booked: set[datetime],
    days: int = BOOKING_WINDOW_DAYS,
) -> list[datetime]:
    """Free slots for a doctor over the next `days` days, as UTC datetimes."""
    tz = get_settings().tz
    local_now = now.astimezone(tz)
    earliest = now + timedelta(minutes=MIN_LEAD_MINUTES)
    step = timedelta(minutes=duration_minutes)
    slots: list[datetime] = []

    for offset in range(days):
        day: date = local_now.date() + timedelta(days=offset)
        if day.isoweekday() not in doctor.work_days:
            continue
        start = datetime.combine(day, doctor.work_start, tzinfo=tz)
        end = datetime.combine(day, doctor.work_end, tzinfo=tz)
        current = start
        while current + step <= end:
            slot_utc = current.astimezone(UTC)
            if slot_utc >= earliest and slot_utc not in booked:
                slots.append(slot_utc)
            current += step
    return slots


async def _booked_starts(session: AsyncSession, doctor_id: int, now: datetime) -> set[datetime]:
    rows = await session.scalars(
        select(Booking.start_at).where(
            Booking.doctor_id == doctor_id,
            Booking.status != "cancelled",
            Booking.start_at >= now - timedelta(days=1),
        )
    )
    return {as_utc(dt) for dt in rows}


async def available_slots(session: AsyncSession, doctor: Doctor, now: datetime | None = None) -> list[datetime]:
    now = now or datetime.now(UTC)
    service = await session.get(Service, doctor.service_id)
    booked = await _booked_starts(session, doctor.id, now)
    return generate_slots(doctor, service.duration_minutes, now, booked)


async def create_booking(
    session: AsyncSession,
    *,
    user_id: int,
    doctor_id: int,
    start_at: datetime,
    patient_name: str,
    phone: str,
    comment: str,
    event_id: str,
    now: datetime | None = None,
) -> Booking:
    doctor = await session.get(Doctor, doctor_id)
    if doctor is None:
        raise BookingError("Shifokor topilmadi.")

    start_at = as_utc(start_at)
    if start_at not in await available_slots(session, doctor, now):
        raise BookingError("Bu vaqt band yoki mavjud emas. Iltimos, boshqa vaqtni tanlang.")

    booking = Booking(
        user_id=user_id,
        doctor_id=doctor.id,
        service_id=doctor.service_id,
        start_at=start_at,
        patient_name=patient_name.strip(),
        phone=phone,
        comment=comment.strip(),
        event_id=event_id,
    )
    session.add(booking)
    try:
        await session.commit()
    except IntegrityError as exc:  # someone booked the same slot a moment earlier
        await session.rollback()
        raise BookingError("Bu vaqtni hozirgina boshqa bemor band qildi. Boshqa vaqtni tanlang.") from exc
    await session.refresh(booking, ["doctor", "service"])
    return booking
