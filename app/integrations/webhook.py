"""Signed outbound webhook, so n8n (or Make, Zapier) can react to new bookings.

The receiver checks `X-Clinic-Signature` = sha256=HMAC_SHA256(secret, raw body)
to make sure the request really came from this app.
"""

import hashlib
import hmac
import json

import httpx

from app.booking import as_utc
from app.config import get_settings
from app.models import Booking


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def booking_payload(booking: Booking, source: str) -> dict:
    tz = get_settings().tz
    return {
        "event": "booking.created",
        "booking": {
            "id": booking.id,
            "start_at": as_utc(booking.start_at).astimezone(tz).isoformat(),
            "service": booking.service.name,
            "price": booking.service.price,
            "doctor": booking.doctor.full_name,
            "specialty": booking.doctor.specialty,
            "patient_name": booking.patient_name,
            "phone": booking.phone,
            "comment": booking.comment,
            "telegram_user_id": booking.user_id,
            "source": source,
        },
    }


async def send_booking(booking: Booking, source: str, client: httpx.AsyncClient | None = None) -> int:
    settings = get_settings()
    body = json.dumps(booking_payload(booking, source), ensure_ascii=False).encode()
    headers = {"Content-Type": "application/json", "X-Clinic-Event": "booking.created"}
    if settings.automation_webhook_secret:
        headers["X-Clinic-Signature"] = sign(body, settings.automation_webhook_secret)
    async with client or httpx.AsyncClient(timeout=10) as http:
        response = await http.post(settings.automation_webhook_url, content=body, headers=headers)
        response.raise_for_status()
        return response.status_code
