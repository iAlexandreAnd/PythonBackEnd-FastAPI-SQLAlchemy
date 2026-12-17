"""Business rules: what is "available", how a doctor is chosen, booking.

The functions receive a database session and know nothing about HTTP.

How double booking is prevented:
1. Row lock: SELECT ... FOR UPDATE SKIP LOCKED locks the chosen availability
   until commit. A concurrent request for the same time skips that row and
   picks another free doctor; if none is left, the slot is unavailable.
2. Unique constraint: appointments.doctor_availability_id is UNIQUE. Under
   READ COMMITTED there is a narrow window where request B locks a row just
   after request A committed its appointment, while B's "has no appointment"
   check still saw the old data. The constraint rejects B's insert and we
   report the slot as unavailable.
"""

from datetime import datetime

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.exceptions import SlotUnavailableError
from app.models import Appointment, DoctorAvailability
from app.schemas import Slot


def is_available() -> ColumnElement[bool]:
    """SQL condition: the availability is in the future and has no appointment yet.

    - func.now() is the database clock, so every app instance agrees on the time.
    - .has() becomes NOT EXISTS (SELECT 1 FROM appointments ...). It reads as
      "has no appointment", and unlike a LEFT JOIN it can be combined with
      FOR UPDATE (Postgres refuses to lock the nullable side of an outer join).
    """
    return and_(
        DoctorAvailability.starts_at > func.now(),
        ~DoctorAvailability.appointment.has(),
    )


def list_available_slots(db: Session) -> list[Slot]:
    """One entry per start time, with how many doctors are free at that time."""
    query = (
        select(
            DoctorAvailability.starts_at,
            func.count(DoctorAvailability.id).label("available_doctors"),
        )
        .where(is_available())
        .group_by(DoctorAvailability.starts_at)
        .order_by(DoctorAvailability.starts_at)
    )
    rows = db.execute(query).all()
    return [
        Slot(starts_at=row.starts_at, available_doctors=row.available_doctors)
        for row in rows
    ]


def book_slot(db: Session, starts_at: datetime) -> Appointment:
    """Book one free doctor at the given start time, or raise SlotUnavailableError."""
    availability = find_free_availability_and_lock_it(db, starts_at)
    if availability is None:
        raise SlotUnavailableError(starts_at)

    appointment = Appointment(availability=availability)
    db.add(appointment)
    try:
        db.commit()
    except IntegrityError:
        # Safety net: another request booked this availability between our
        # check and our insert. The UNIQUE constraint rejected the duplicate.
        db.rollback()
        raise SlotUnavailableError(starts_at)

    db.refresh(appointment)
    return appointment


def find_free_availability_and_lock_it(
    db: Session, starts_at: datetime
) -> DoctorAvailability | None:
    """Pick the free availability with the lowest id, locking its row until commit.

    Lowest id is the doctor selection rule: deterministic, easy to test and explain.

    SKIP LOCKED: if another request is currently booking a row, skip it and
    take the next free doctor instead of waiting for that request to finish.
    """
    query = (
        select(DoctorAvailability)
        .where(DoctorAvailability.starts_at == starts_at, is_available())
        .order_by(DoctorAvailability.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    return db.scalars(query).first()
