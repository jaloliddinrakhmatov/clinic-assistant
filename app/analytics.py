"""Funnel tracking: record each step a user takes and report conversion between steps."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FunnelEvent, TelegramUser

# The order a patient goes through, from first contact to a booked visit.
FUNNEL_STEPS = ["bot_start", "webapp_open", "service_selected", "slot_selected", "booking_created"]
STEP_LABELS = {
    "bot_start": "Botni ishga tushirdi",
    "webapp_open": "Yozilishni boshladi (chat yoki Mini App)",
    "service_selected": "Xizmat tanladi",
    "slot_selected": "Vaqt tanladi",
    "booking_created": "Qabulga yozildi",
}
# Events the Mini App may send. booking_created is only recorded by the server.
CLIENT_EVENTS = {"webapp_open", "service_selected", "slot_selected"}


async def track(session: AsyncSession, user_id: int, name: str, properties: dict | None = None) -> None:
    user = await session.get(TelegramUser, user_id)
    session.add(
        FunnelEvent(
            user_id=user_id,
            name=name,
            source=user.source if user else "organic",
            properties=properties or {},
        )
    )
    await session.commit()


@dataclass
class FunnelStep:
    name: str
    label: str
    users: int
    from_previous: float | None  # share of the previous step's users, 0..1
    from_start: float | None  # share of the first step's users, 0..1


def build_funnel(user_steps: dict[int, set[str]], steps: list[str] = FUNNEL_STEPS) -> list[FunnelStep]:
    """A user counts at a step only if they also reached every step before it."""
    remaining = set(user_steps)
    result: list[FunnelStep] = []
    first = previous = None
    for step in steps:
        remaining = {u for u in remaining if step in user_steps[u]}
        count = len(remaining)
        if first is None:
            first = count
        result.append(
            FunnelStep(
                name=step,
                label=STEP_LABELS.get(step, step),
                users=count,
                from_previous=(count / previous) if previous else None,
                from_start=(count / first) if first else None,
            )
        )
        previous = count
    return result


async def funnel_report(
    session: AsyncSession, since: datetime, source: str | None = None
) -> tuple[list[FunnelStep], list[tuple[str, int, int]]]:
    """The funnel for a period, plus (source, users started, bookings) per campaign source."""
    query = select(FunnelEvent.user_id, FunnelEvent.name, FunnelEvent.source).where(FunnelEvent.created_at >= since)
    rows = (await session.execute(query)).all()

    # The funnel follows the source filter; the sources table always shows every source.
    user_steps: dict[int, set[str]] = {}
    by_source: dict[str, tuple[set[int], set[int]]] = {}
    for user_id, name, src in rows:
        if not source or src == source:
            user_steps.setdefault(user_id, set()).add(name)
        started, booked = by_source.setdefault(src, (set(), set()))
        if name == "bot_start":
            started.add(user_id)
        if name == "booking_created":
            booked.add(user_id)

    sources = sorted(
        ((src, len(started), len(booked)) for src, (started, booked) in by_source.items()),
        key=lambda row: row[1],
        reverse=True,
    )
    return build_funnel(user_steps), sources
