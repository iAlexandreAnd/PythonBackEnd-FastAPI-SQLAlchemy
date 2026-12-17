from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.exceptions import SlotUnavailableError
from app.schemas import (
    AppointmentRequest,
    AppointmentResponse,
    SlotList,
    to_appointment_response,
)
from app.services import book_slot, list_available_slots


app = FastAPI(title="Backend Technical Exercise")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root() -> dict[str, str]:
    return {"message": "Backend starter is running"}


@app.get("/health")
def healthcheck(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


# Routes are plain `def`: SQLAlchemy is used synchronously, and FastAPI runs
# sync routes in a thread pool so they do not block each other.


@app.get("/api/slots", response_model=SlotList)
def get_slots(db: Session = Depends(get_db)) -> SlotList:
    """Future, unbooked slots, aggregated by start time and sorted."""
    return SlotList(slots=list_available_slots(db))


@app.post("/api/appointments", status_code=201, response_model=AppointmentResponse)
def create_appointment(
    request: AppointmentRequest, db: Session = Depends(get_db)
) -> AppointmentResponse:
    """Book a free doctor at the requested start time.

    409 for every "cannot book this time" case (fully booked, past, unknown):
    for the user they all mean "pick another slot".
    Invalid bodies get FastAPI's default 422.
    """
    try:
        appointment = book_slot(db, request.starts_at)
    except SlotUnavailableError:
        raise HTTPException(status_code=409, detail="This slot is no longer available.")

    return to_appointment_response(appointment)
