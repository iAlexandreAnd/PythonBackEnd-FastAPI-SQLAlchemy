import threading
from datetime import datetime

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.exceptions import SlotUnavailableError
from app.models import Appointment, Doctor, DoctorAvailability
from app.services import book_slot
from app.tests.conftest import FUTURE, PAST, SLOT_LENGTH

UNAVAILABLE = {"detail": "This slot is no longer available."}


def book(client, starts_at: datetime | str):
    if isinstance(starts_at, datetime):
        starts_at = starts_at.isoformat()
    return client.post("/api/appointments", json={"startsAt": starts_at})


def test_booking_a_free_slot(client, db: Session, make_doctor, make_availability):
    availability = make_availability(make_doctor("Dr. A"), FUTURE)

    response = book(client, FUTURE)

    assert response.status_code == 201
    body = response.json()
    assert body["startsAt"] == "2100-01-01T10:00:00Z"
    assert body["endsAt"] == "2100-01-01T10:30:00Z"
    assert body["doctor"] == {"fullName": "Dr. A", "specialty": "General Medicine"}

    appointment = db.get(Appointment, body["id"])
    assert appointment.doctor_availability_id == availability.id


def test_same_time_twice_with_one_doctor(client, make_doctor, make_availability):
    make_availability(make_doctor(), FUTURE)

    assert book(client, FUTURE).status_code == 201

    second = book(client, FUTURE)
    assert second.status_code == 409
    assert second.json() == UNAVAILABLE


def test_same_time_twice_with_two_doctors(client, make_doctor, make_availability):
    make_availability(make_doctor("Dr. A"), FUTURE)
    make_availability(make_doctor("Dr. B"), FUTURE)

    first = book(client, FUTURE)
    second = book(client, FUTURE)

    assert first.status_code == 201
    assert second.status_code == 201
    assert {first.json()["doctor"]["fullName"], second.json()["doctor"]["fullName"]} == {
        "Dr. A",
        "Dr. B",
    }


def test_past_time_is_unavailable(client, make_doctor, make_availability):
    make_availability(make_doctor(), PAST)

    response = book(client, PAST)

    assert response.status_code == 409
    assert response.json() == UNAVAILABLE


def test_unknown_time_is_unavailable(client):
    response = book(client, FUTURE + SLOT_LENGTH / 3)  # 10:10, no availability there

    assert response.status_code == 409
    assert response.json() == UNAVAILABLE


@pytest.mark.parametrize(
    "body",
    [
        {},  # startsAt missing
        {"startsAt": "not a date"},
        {"startsAt": "2100-01-01T10:00:00"},  # no timezone
    ],
)
def test_invalid_body_is_rejected(client, body):
    response = client.post("/api/appointments", json=body)

    assert response.status_code == 422


def test_body_that_is_not_json_is_rejected(client):
    response = client.post(
        "/api/appointments",
        content="hello",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422


def test_database_rejects_two_appointments_for_one_availability(
    db: Session, make_doctor, make_availability
):
    availability = make_availability(make_doctor(), FUTURE)
    db.add(Appointment(availability=availability))
    db.flush()

    db.add(Appointment(doctor_availability_id=availability.id))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()


def test_concurrent_bookings_of_the_last_doctor():
    """Two requests at the same moment for one free doctor: exactly one wins.

    Uses real sessions (not the rolled-back test session) because each
    request must run in its own transaction for locking to matter.
    Everything created here is deleted at the end.
    """
    setup = SessionLocal()
    doctor = Doctor(full_name="Dr. Concurrency", specialty="General Medicine")
    availability = DoctorAvailability(doctor=doctor, starts_at=FUTURE, ends_at=FUTURE + SLOT_LENGTH)
    setup.add_all([doctor, availability])
    setup.commit()

    results: list[str] = []
    start_together = threading.Barrier(2)

    def try_to_book() -> None:
        session = SessionLocal()
        try:
            start_together.wait()
            book_slot(session, FUTURE)
            results.append("booked")
        except SlotUnavailableError:
            results.append("unavailable")
        finally:
            session.close()

    threads = [threading.Thread(target=try_to_book) for _ in range(2)]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        assert sorted(results) == ["booked", "unavailable"]
        appointment_count = len(
            setup.scalars(
                select(Appointment).where(Appointment.doctor_availability_id == availability.id)
            ).all()
        )
        assert appointment_count == 1
    finally:
        setup.execute(delete(Appointment).where(Appointment.doctor_availability_id == availability.id))
        setup.execute(delete(DoctorAvailability).where(DoctorAvailability.id == availability.id))
        setup.execute(delete(Doctor).where(Doctor.id == doctor.id))
        setup.commit()
        setup.close()
