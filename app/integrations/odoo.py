"""Create a CRM lead in Odoo for every booking, over Odoo's JSON-RPC API.

Authenticate with an API key (Odoo: Preferences > Account Security > New API Key).
JSON-RPC works on Odoo 14-19. Odoo 19 also offers the newer /json/2 API; switching
to it only changes `_call` below.
"""

import itertools

import httpx

from app.booking import as_utc
from app.config import get_settings
from app.models import Booking

_ids = itertools.count(1)


class OdooError(Exception):
    pass


async def _call(http: httpx.AsyncClient, service: str, method: str, *args):
    settings = get_settings()
    response = await http.post(
        f"{settings.odoo_url.rstrip('/')}/jsonrpc",
        json={
            "jsonrpc": "2.0",
            "method": "call",
            "id": next(_ids),
            "params": {"service": service, "method": method, "args": list(args)},
        },
    )
    response.raise_for_status()
    body = response.json()
    if body.get("error"):
        message = body["error"].get("data", {}).get("message") or body["error"].get("message")
        raise OdooError(message)
    return body["result"]


def lead_values(booking: Booking, source: str) -> dict:
    local_time = as_utc(booking.start_at).astimezone(get_settings().tz).strftime("%d.%m.%Y %H:%M")
    return {
        "name": f"Qabul: {booking.service.name} — {booking.patient_name}",
        "contact_name": booking.patient_name,
        "phone": booking.phone,
        "description": (
            f"Shifokor: {booking.doctor.full_name} ({booking.doctor.specialty})\n"
            f"Vaqt: {local_time}\n"
            f"Manba: {source}\n"
            f"Izoh: {booking.comment or '-'}\n"
            f"Telegram ID: {booking.user_id}"
        ),
        "expected_revenue": booking.service.price,
    }


async def create_lead(booking: Booking, source: str, client: httpx.AsyncClient | None = None) -> int:
    settings = get_settings()
    async with client or httpx.AsyncClient(timeout=15) as http:
        uid = await _call(http, "common", "login", settings.odoo_db, settings.odoo_login, settings.odoo_api_key)
        if not uid:
            raise OdooError("Odoo login failed: check ODOO_DB, ODOO_LOGIN and ODOO_API_KEY")
        return await _call(
            http,
            "object",
            "execute_kw",
            settings.odoo_db,
            uid,
            settings.odoo_api_key,
            "crm.lead",
            "create",
            [lead_values(booking, source)],
        )
