import hashlib
import hmac
import json
from datetime import UTC, datetime

import httpx
import pytest

from app.integrations import meta_capi, odoo, webhook
from app.models import Booking, Doctor, Service


@pytest.fixture
def booking() -> Booking:
    service = Service(id=1, name="Kardiolog konsultatsiyasi", price=250_000, duration_minutes=30)
    doctor = Doctor(id=2, full_name="Aziz Tursunov", specialty="Kardiolog", service_id=1)
    return Booking(
        id=10,
        user_id=42,
        doctor_id=2,
        service_id=1,
        doctor=doctor,
        service=service,
        start_at=datetime(2026, 12, 14, 5, 0, tzinfo=UTC),
        patient_name="Aziza Karimova",
        phone="+998901234567",
        comment="",
        event_id="evt-123",
    )


# ---------- Meta Conversions API ----------


def test_phone_normalization():
    assert meta_capi.normalize_phone("+998 (90) 123-45-67") == "998901234567"
    assert meta_capi.normalize_phone("90 123 45 67") == "998901234567"


def test_schedule_event_hashes_personal_data(booking):
    event = meta_capi.build_schedule_event(booking, client_ip="1.2.3.4", user_agent="UA", fbp="fb.1.1.1")
    user = event["user_data"]
    assert event["event_name"] == "Schedule"
    assert event["event_id"] == "evt-123"  # same id as the browser Pixel event -> deduplicated
    assert user["ph"] == [hashlib.sha256(b"998901234567").hexdigest()]
    assert user["fn"] == [hashlib.sha256(b"aziza").hexdigest()]
    assert "Aziza" not in json.dumps(event) and "998901234567" not in json.dumps(event)
    assert event["custom_data"] == {
        "currency": "UZS",
        "value": 250_000,
        "content_name": "Kardiolog konsultatsiyasi",
        "content_category": "Kardiolog",
    }


async def test_send_events_posts_to_graph_api(settings, monkeypatch):
    monkeypatch.setattr(settings, "meta_pixel_id", "PIXEL1")
    monkeypatch.setattr(settings, "meta_access_token", "TOKEN1")
    monkeypatch.setattr(settings, "meta_test_event_code", "TEST42")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"events_received": 1})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await meta_capi.send_events([{"event_name": "Schedule"}], http)
    assert result == {"events_received": 1}
    assert seen["url"] == f"https://graph.facebook.com/{settings.meta_api_version}/PIXEL1/events"
    assert seen["body"]["test_event_code"] == "TEST42"


# ---------- Odoo ----------


async def test_odoo_creates_crm_lead(booking, settings, monkeypatch):
    for key, value in {
        "odoo_url": "https://odoo.test",
        "odoo_db": "clinic",
        "odoo_login": "bot@clinic.uz",
        "odoo_api_key": "KEY",
    }.items():
        monkeypatch.setattr(settings, key, value)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = json.loads(request.content)["params"]
        calls.append(params)
        result = 7 if params["method"] == "login" else 555
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": result})

    lead_id = await odoo.create_lead(booking, "fb_ads", httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    assert lead_id == 555
    assert calls[0]["args"] == ["clinic", "bot@clinic.uz", "KEY"]
    db, uid, _key, model, method, (values,) = calls[1]["args"]
    assert (db, uid, model, method) == ("clinic", 7, "crm.lead", "create")
    assert values["phone"] == "+998901234567"
    assert "10:00" in values["description"]  # 05:00 UTC shown in Tashkent time
    assert "fb_ads" in values["description"]


async def test_odoo_error_is_raised(booking, settings, monkeypatch):
    monkeypatch.setattr(settings, "odoo_url", "https://odoo.test")

    def handler(request):
        return httpx.Response(
            200,
            json={"jsonrpc": "2.0", "error": {"message": "Odoo Server Error", "data": {"message": "Access Denied"}}},
        )

    with pytest.raises(odoo.OdooError, match="Access Denied"):
        await odoo.create_lead(booking, "organic", httpx.AsyncClient(transport=httpx.MockTransport(handler)))


# ---------- n8n webhook ----------


async def test_webhook_is_signed(booking, settings, monkeypatch):
    monkeypatch.setattr(settings, "automation_webhook_url", "https://n8n.test/webhook/booking")
    monkeypatch.setattr(settings, "automation_webhook_secret", "s3cret")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"], seen["headers"] = request.content, request.headers
        return httpx.Response(200)

    await webhook.send_booking(booking, "ig_story", httpx.AsyncClient(transport=httpx.MockTransport(handler)))

    expected = "sha256=" + hmac.new(b"s3cret", seen["body"], hashlib.sha256).hexdigest()
    assert seen["headers"]["X-Clinic-Signature"] == expected
    payload = json.loads(seen["body"])
    assert payload["event"] == "booking.created"
    assert payload["booking"]["start_at"] == "2026-12-14T10:00:00+05:00"
    assert payload["booking"]["source"] == "ig_story"
