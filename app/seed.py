"""Demo catalogue based on public info from vivamed.uz, inserted on first start.

Prices are the "from" prices shown on the site. Doctors are listed by role, not by real
names, and the schedules are demo values (the clinic itself works 24/7).
"""

from datetime import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Doctor, Service

SERVICES = [
    ("Kardiolog-revmatolog konsultatsiyasi", "Yurak, qon bosimi va bo'g'imlar bo'yicha ko'rik, EKG.", 250_000, 30),
    ("Ginekolog konsultatsiyasi", "Ayollar salomatligi bo'yicha ko'rik va maslahat.", 230_000, 30),
    ("Jarroh konsultatsiyasi", "Umumiy jarrohlik bo'yicha ko'rik, operatsiya rejasi.", 230_000, 30),
    ("UZI: bachadon va ortiqlar", "Transvaginal ultratovush tekshiruvi (Philips apparati).", 140_000, 20),
    ("MSKT tekshiruvi", "Siemens MSKT. Narx sohaga qarab, masalan tirsak bo'g'imlari.", 300_000, 20),
]

EVERY_DAY = [1, 2, 3, 4, 5, 6, 7]
MON_SAT = [1, 2, 3, 4, 5, 6]

DOCTORS = [
    ("Kardiolog-revmatolog", "Kardiologiya – Terapiya", 0, time(8, 0), time(18, 0), MON_SAT),
    ("Ginekolog", "Ginekologiya", 1, time(8, 0), time(18, 0), MON_SAT),
    ("Jarroh", "Jarrohlik", 2, time(9, 0), time(17, 0), [1, 2, 3, 4, 5]),
    ("UZI shifokori", "UZI", 3, time(8, 0), time(18, 0), EVERY_DAY),
    ("Rentgenolog", "MSKT", 4, time(8, 0), time(18, 0), EVERY_DAY),
]


async def seed_demo_data(session: AsyncSession) -> None:
    if await session.scalar(select(func.count(Service.id))):
        return
    services = [Service(name=n, description=d, price=p, duration_minutes=m) for n, d, p, m in SERVICES]
    session.add_all(services)
    await session.flush()
    session.add_all(
        Doctor(full_name=name, specialty=spec, service_id=services[idx].id, work_start=ws, work_end=we, work_days=days)
        for name, spec, idx, ws, we, days in DOCTORS
    )
    await session.commit()
