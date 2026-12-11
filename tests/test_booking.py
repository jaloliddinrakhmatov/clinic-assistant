from datetime import UTC, datetime, time

from app.booking import generate_slots
from app.models import Doctor


def make_doctor(**kwargs) -> Doctor:
    defaults = dict(
        id=1,
        full_name="Test",
        specialty="Terapevt",
        service_id=1,
        work_start=time(9, 0),
        work_end=time(12, 0),
        work_days=[1, 2, 3, 4, 5],
    )
    return Doctor(**(defaults | kwargs))


# Monday 2026-12-14, 07:00 in Tashkent (UTC+5) = 02:00 UTC
MONDAY_MORNING = datetime(2026, 12, 14, 2, 0, tzinfo=UTC)


def test_slots_follow_working_hours_in_clinic_timezone():
    slots = generate_slots(make_doctor(), 30, MONDAY_MORNING, set(), days=1)
    # 09:00-12:00 Tashkent in 30-minute steps = 6 slots, first one 09:00 local = 04:00 UTC
    assert len(slots) == 6
    assert slots[0] == datetime(2026, 12, 14, 4, 0, tzinfo=UTC)
    assert slots[-1] == datetime(2026, 12, 14, 6, 30, tzinfo=UTC)


def test_slots_skip_days_off():
    saturday = datetime(2026, 12, 19, 2, 0, tzinfo=UTC)
    assert generate_slots(make_doctor(), 30, saturday, set(), days=1) == []


def test_slots_need_one_hour_lead_time():
    # 09:40 local: anything before 10:40 is too soon, so the first bookable slot is 11:00
    now = datetime(2026, 12, 14, 4, 40, tzinfo=UTC)
    slots = generate_slots(make_doctor(), 30, now, set(), days=1)
    assert slots[0] == datetime(2026, 12, 14, 6, 0, tzinfo=UTC)  # 11:00 local


def test_booked_slots_are_hidden():
    taken = datetime(2026, 12, 14, 4, 0, tzinfo=UTC)
    slots = generate_slots(make_doctor(), 30, MONDAY_MORNING, {taken}, days=1)
    assert taken not in slots
    assert len(slots) == 5


def _first_slot(client) -> tuple[int, str]:
    service = client.get("/api/services").json()[0]
    doctor_id = service["doctors"][0]["id"]
    days = client.get(f"/api/doctors/{doctor_id}/slots").json()
    return doctor_id, days[0]["times"][0]["start_at"]


def test_same_slot_cannot_be_booked_twice(client):
    doctor_id, start_at = _first_slot(client)
    body = {"doctor_id": doctor_id, "start_at": start_at, "patient_name": "Aziza Karimova", "phone": "+998901234567"}

    first = client.post("/api/bookings", json=body)
    second = client.post("/api/bookings", json=body | {"patient_name": "Boshqa bemor"})

    assert first.status_code == 201
    assert second.status_code == 409
    # The slot disappears from the list after booking
    days = client.get(f"/api/doctors/{doctor_id}/slots").json()
    assert start_at not in [t["start_at"] for d in days for t in d["times"]]


def test_time_outside_schedule_is_rejected(client):
    doctor_id, _ = _first_slot(client)
    body = {
        "doctor_id": doctor_id,
        "start_at": "2026-12-14T23:13:00+00:00",
        "patient_name": "Ali Valiyev",
        "phone": "+998901234567",
    }
    assert client.post("/api/bookings", json=body).status_code == 409


def test_phone_is_validated_and_normalized(client):
    doctor_id, start_at = _first_slot(client)
    base = {"doctor_id": doctor_id, "start_at": start_at, "patient_name": "Ali Valiyev"}
    assert client.post("/api/bookings", json=base | {"phone": "12345"}).status_code == 422
    assert client.post("/api/bookings", json=base | {"phone": "(90) 123-45-67"}).status_code == 201
