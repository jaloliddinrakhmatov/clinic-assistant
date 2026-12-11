"""Fill the database with realistic fake traffic so the dashboard has something to show.

    uv run python -m scripts.demo_data

Creates users from several campaign sources who drop off at different funnel steps,
and real bookings for those who finish. Uses fake Telegram ids starting at 9_000_000.
"""

import asyncio
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.analytics import FUNNEL_STEPS
from app.booking import available_slots
from app.db import SessionLocal, init_db
from app.models import Booking, Doctor, FunnelEvent, TelegramUser
from app.seed import seed_demo_data

# source: (users, chance to continue at each step after bot_start)
SOURCES = {
    "ig_story": (120, [0.78, 0.70, 0.62, 0.66]),
    "fb_ads": (95, [0.72, 0.64, 0.55, 0.58]),
    "google": (60, [0.83, 0.75, 0.70, 0.72]),
    "organic": (45, [0.86, 0.80, 0.74, 0.78]),
}
FIRST_NAMES = ["Aziza", "Jasur", "Malika", "Sardor", "Dilnoza", "Bekzod", "Nodira", "Otabek", "Kamola", "Rustam"]
LAST_NAMES = ["Karimova", "Tursunov", "Yusupova", "Aliyev", "Rahimova", "Saidov", "Ergasheva", "Nazarov"]


async def main() -> None:
    random.seed(7)
    await init_db()
    async with SessionLocal() as session:
        await seed_demo_data(session)
        await session.execute(delete(FunnelEvent).where(FunnelEvent.user_id >= 9_000_000))
        await session.execute(delete(Booking).where(Booking.user_id >= 9_000_000))
        await session.execute(delete(TelegramUser).where(TelegramUser.id >= 9_000_000))
        await session.commit()

        doctors = (await session.scalars(select(Doctor))).all()
        now = datetime.now(UTC)
        user_id = 9_000_000
        for source, (count, rates) in SOURCES.items():
            for _ in range(count):
                user_id += 1
                first = random.choice(FIRST_NAMES)
                started = now - timedelta(days=random.uniform(0, 28), hours=random.uniform(0, 10))
                session.add(TelegramUser(id=user_id, first_name=first, source=source))
                steps = [FUNNEL_STEPS[0]]
                for step, rate in zip(FUNNEL_STEPS[1:], rates, strict=True):
                    if random.random() > rate:
                        break
                    steps.append(step)
                for i, step in enumerate(steps):
                    at = started + timedelta(minutes=2 * i)
                    session.add(FunnelEvent(user_id=user_id, name=step, source=source, created_at=at))
                if steps[-1] == "booking_created":
                    doctor = random.choice(doctors)
                    slots = await available_slots(session, doctor)
                    if slots:
                        session.add(
                            Booking(
                                user_id=user_id,
                                doctor_id=doctor.id,
                                service_id=doctor.service_id,
                                start_at=random.choice(slots[:40]),
                                patient_name=f"{first} {random.choice(LAST_NAMES)}",
                                phone=f"+99800{random.randint(1000000, 9999999)}",  # operator code 00 does not exist
                                event_id=f"demo-{user_id}",
                                created_at=started,
                            )
                        )
                await session.flush()
        await session.commit()
    print(f"Demo traffic created for {user_id - 9_000_000} users.")


if __name__ == "__main__":
    asyncio.run(main())
