"""Meta Conversions API: report bookings to Meta from the server.

The Mini App also fires the browser Pixel with the same event_id, so Meta counts
the booking once even when both arrive (deduplication). The server event still
arrives when an ad blocker or the in-app browser blocks the Pixel.
"""

import hashlib
import re
import time

import httpx

from app.config import get_settings
from app.models import Booking

GRAPH_URL = "https://graph.facebook.com/{version}/{pixel_id}/events"


def sha256(value: str) -> str:
    return hashlib.sha256(value.strip().lower().encode()).hexdigest()


def normalize_phone(phone: str) -> str:
    """Meta wants digits only, with the country code: +998 (90) 123-45-67 -> 998901234567."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 9:  # local number without the country code
        digits = "998" + digits
    return digits


def build_schedule_event(
    booking: Booking,
    *,
    client_ip: str | None,
    user_agent: str | None,
    fbp: str | None = None,
    fbc: str | None = None,
) -> dict:
    settings = get_settings()
    first_name = booking.patient_name.split()[0] if booking.patient_name.split() else ""
    user_data: dict = {
        "ph": [sha256(normalize_phone(booking.phone))],
        "external_id": [sha256(str(booking.user_id))],
        "country": [sha256("uz")],
    }
    if first_name:
        user_data["fn"] = [sha256(first_name)]
    if client_ip:
        user_data["client_ip_address"] = client_ip
    if user_agent:
        user_data["client_user_agent"] = user_agent
    if fbp:
        user_data["fbp"] = fbp
    if fbc:
        user_data["fbc"] = fbc

    return {
        "event_name": "Schedule",
        "event_time": int(time.time()),
        "event_id": booking.event_id,
        "action_source": "website",
        "event_source_url": f"{settings.public_url}/webapp",
        "user_data": user_data,
        "custom_data": {
            "currency": settings.currency,
            "value": booking.service.price,
            "content_name": booking.service.name,
            "content_category": booking.doctor.specialty,
        },
    }


async def send_events(events: list[dict], client: httpx.AsyncClient | None = None) -> dict:
    settings = get_settings()
    url = GRAPH_URL.format(version=settings.meta_api_version, pixel_id=settings.meta_pixel_id)
    payload: dict = {"data": events, "access_token": settings.meta_access_token}
    if settings.meta_test_event_code:
        payload["test_event_code"] = settings.meta_test_event_code

    async with client or httpx.AsyncClient(timeout=10) as http:
        response = await http.post(url, json=payload)
        response.raise_for_status()
        return response.json()
