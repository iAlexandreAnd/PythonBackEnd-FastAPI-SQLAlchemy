"""Shared test fixtures.

Every test runs inside a database transaction that is rolled back at the end
(SQLAlchemy's "join an external transaction" recipe), so tests never leave
data behind and do not depend on each other.

Tests create their own doctors and availabilities in the year 2100 (future)
or 2000 (past), far from the seeded data, so the seed never interferes.
"""

from collections.abc import Callable, Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import engine, get_db
from app.main import app
from app.models import Doctor, DoctorAvailability

FUTURE = datetime(2100, 1, 1, 10, 0, tzinfo=timezone.utc)
PAST = datetime(2000, 1, 1, 10, 0, tzinfo=timezone.utc)
SLOT_LENGTH = timedelta(minutes=30)


@pytest.fixture
def db() -> Generator[Session, None, None]:
    """A session whose changes are all rolled back after the test.

    join_transaction_mode="create_savepoint": when the code under test calls
    commit() or rollback(), only a savepoint is released or rolled back; the
    outer transaction stays open and is rolled back here.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    yield session

    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    """An HTTP client for the app, using the rolled-back session above."""
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def make_doctor(db: Session) -> Callable[..., Doctor]:
    def _make_doctor(full_name: str = "Dr. Test") -> Doctor:
        doctor = Doctor(full_name=full_name, specialty="General Medicine")
        db.add(doctor)
        db.flush()
        return doctor

    return _make_doctor


@pytest.fixture
def make_availability(db: Session) -> Callable[..., DoctorAvailability]:
    def _make_availability(doctor: Doctor, starts_at: datetime) -> DoctorAvailability:
        availability = DoctorAvailability(
            doctor=doctor, starts_at=starts_at, ends_at=starts_at + SLOT_LENGTH
        )
        db.add(availability)
        db.flush()
        return availability

    return _make_availability
