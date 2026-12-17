from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Appointment
from app.tests.conftest import FUTURE, PAST, SLOT_LENGTH


def get_test_slots(client: TestClient) -> list[dict]:
    """GET /api/slots, keeping only the slots created by the tests (year 2100)."""
    response = client.get("/api/slots")
    assert response.status_code == 200
    return [slot for slot in response.json()["slots"] if slot["startsAt"].startswith("2100-")]


def as_json(starts_at: datetime) -> str:
    return starts_at.isoformat().replace("+00:00", "Z")


def test_doctors_at_the_same_time_are_one_slot(client, make_doctor, make_availability):
    make_availability(make_doctor("Dr. A"), FUTURE)
    make_availability(make_doctor("Dr. B"), FUTURE)

    assert get_test_slots(client) == [{"startsAt": as_json(FUTURE), "availableDoctors": 2}]


def test_booked_availability_is_not_counted(client, db: Session, make_doctor, make_availability):
    booked = make_availability(make_doctor("Dr. A"), FUTURE)
    make_availability(make_doctor("Dr. B"), FUTURE)
    db.add(Appointment(availability=booked))
    db.flush()

    assert get_test_slots(client) == [{"startsAt": as_json(FUTURE), "availableDoctors": 1}]


def test_fully_booked_time_disappears(client, db: Session, make_doctor, make_availability):
    booked = make_availability(make_doctor(), FUTURE)
    db.add(Appointment(availability=booked))
    db.flush()

    assert get_test_slots(client) == []


def test_past_availabilities_are_excluded(client, make_doctor, make_availability):
    make_availability(make_doctor(), PAST)

    starts_at_values = [slot["startsAt"] for slot in client.get("/api/slots").json()["slots"]]
    assert as_json(PAST) not in starts_at_values


def test_slots_are_sorted_by_start_time(client, make_doctor, make_availability):
    doctor = make_doctor()
    # Created out of order on purpose.
    make_availability(doctor, FUTURE + 2 * SLOT_LENGTH)
    make_availability(doctor, FUTURE)
    make_availability(doctor, FUTURE + SLOT_LENGTH)

    starts_at_values = [slot["startsAt"] for slot in get_test_slots(client)]
    assert starts_at_values == [
        as_json(FUTURE),
        as_json(FUTURE + SLOT_LENGTH),
        as_json(FUTURE + 2 * SLOT_LENGTH),
    ]
