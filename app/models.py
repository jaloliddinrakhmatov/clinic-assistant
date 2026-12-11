from datetime import datetime, time

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, String, Text, Time, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class TelegramUser(Base):
    __tablename__ = "telegram_users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user id
    first_name: Mapped[str] = mapped_column(String(128), default="")
    username: Mapped[str | None] = mapped_column(String(64))
    language_code: Mapped[str | None] = mapped_column(String(8))
    language: Mapped[str | None] = mapped_column(String(2))  # chosen in the bot: uz, ru or en
    phone: Mapped[str | None] = mapped_column(String(32))  # shared with Telegram's contact button
    # Campaign that brought the user, from the bot deep link: t.me/<bot>?start=<source>
    source: Mapped[str] = mapped_column(String(64), default="organic")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[int] = mapped_column()  # in the clinic currency (UZS)
    duration_minutes: Mapped[int] = mapped_column(default=30)

    doctors: Mapped[list["Doctor"]] = relationship(back_populates="service")


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(128))
    specialty: Mapped[str] = mapped_column(String(128))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    work_start: Mapped[time] = mapped_column(Time, default=time(9, 0))
    work_end: Mapped[time] = mapped_column(Time, default=time(17, 0))
    # ISO weekdays the doctor works: 1 = Monday ... 7 = Sunday
    work_days: Mapped[list[int]] = mapped_column(JSON, default=lambda: [1, 2, 3, 4, 5, 6])

    service: Mapped[Service] = relationship(back_populates="doctors")


class Booking(Base):
    __tablename__ = "bookings"
    # The database itself refuses two active bookings for one doctor at the same time,
    # so two patients clicking the same slot at once cannot both get it. A cancelled
    # booking frees its slot, hence the partial index.
    __table_args__ = (
        Index(
            "uq_doctor_slot_active",
            "doctor_id",
            "start_at",
            unique=True,
            sqlite_where=text("status != 'cancelled'"),
            postgresql_where=text("status != 'cancelled'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("telegram_users.id"))
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"))
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    patient_name: Mapped[str] = mapped_column(String(128))
    phone: Mapped[str] = mapped_column(String(32))
    comment: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="new")
    event_id: Mapped[str] = mapped_column(String(64))  # shared by Pixel and Conversions API
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    doctor: Mapped[Doctor] = relationship()
    service: Mapped[Service] = relationship()


class FunnelEvent(Base):
    """One step a user took. The admin dashboard builds the funnel from these rows."""

    __tablename__ = "funnel_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True)
    name: Mapped[str] = mapped_column(String(32), index=True)
    source: Mapped[str] = mapped_column(String(64), default="organic")
    properties: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class IntegrationLog(Base):
    """Result of every call to an outside system, so failures are visible in the dashboard."""

    __tablename__ = "integration_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    integration: Mapped[str] = mapped_column(String(32))  # meta_capi | odoo | webhook | telegram
    booking_id: Mapped[int | None] = mapped_column()
    ok: Mapped[bool] = mapped_column()
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
