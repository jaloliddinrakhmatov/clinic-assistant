import asyncio

from sqlalchemy import select

from app import notifications
from app.db import SessionLocal
from app.models import IntegrationLog


def book_first_slot(client) -> int:
    doctor_id = client.get("/api/services").json()[0]["doctors"][0]["id"]
    start_at = client.get(f"/api/doctors/{doctor_id}/slots").json()[0]["times"][0]["start_at"]
    body = {"doctor_id": doctor_id, "start_at": start_at, "patient_name": "Aziza Karimova", "phone": "+998901234567"}
    return client.post("/api/bookings", json=body).json()["id"]


def test_one_failing_integration_does_not_block_the_others(client, settings, monkeypatch):
    booking_id = book_first_slot(client)
    monkeypatch.setattr(settings, "odoo_url", "https://odoo.test")
    monkeypatch.setattr(settings, "odoo_db", "db")
    monkeypatch.setattr(settings, "odoo_login", "bot")
    monkeypatch.setattr(settings, "odoo_api_key", "key")
    monkeypatch.setattr(settings, "automation_webhook_url", "https://n8n.test/hook")
    sent = []

    async def odoo_down(booking, source):
        raise ConnectionError("Odoo is down")

    async def webhook_ok(booking, source):
        sent.append((booking.id, source))
        return 200

    monkeypatch.setattr(notifications.odoo, "create_lead", odoo_down)
    monkeypatch.setattr(notifications.webhook, "send_booking", webhook_ok)

    async def run_and_read_logs():
        await notifications.after_booking(booking_id, notifications.RequestMeta(), bot=None)
        async with SessionLocal() as session:
            rows = await session.scalars(select(IntegrationLog).where(IntegrationLog.booking_id == booking_id))
            return {log.integration: log.ok for log in rows}

    logs = asyncio.run(run_and_read_logs())

    assert sent == [(booking_id, "dev")]
    assert logs == {"odoo": False, "webhook": True}


def test_booking_is_counted_in_the_funnel(client):
    book_first_slot(client)
    page = client.get("/admin?days=7", auth=("admin", "test-pass")).text
    assert "Aziza Karimova" in page
