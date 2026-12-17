"""Shape of the JSON going in and out of the API."""

from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.models import Appointment


class CamelCaseModel(BaseModel):
    #Frontend use camelCase so we adapt it to snake_case
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Slot(CamelCaseModel):
    starts_at: datetime
    available_doctors: int


class SlotList(CamelCaseModel):
    # Wrapped in an object (not a bare list) so fields such as pagination
    # can be added later without breaking clients.
    slots: list[Slot]


class AppointmentRequest(CamelCaseModel):
    # AwareDatetime rejects datetimes without a timezone: "10:00" alone is
    # ambiguous, the client must say which timezone it means.
    starts_at: AwareDatetime


class DoctorSummary(CamelCaseModel):
    full_name: str
    specialty: str


class AppointmentResponse(CamelCaseModel):
    id: int
    starts_at: datetime
    ends_at: datetime
    doctor: DoctorSummary


def to_appointment_response(appointment: Appointment) -> AppointmentResponse:
    """Build the API response from an appointment and its availability."""
    availability = appointment.availability
    doctor = availability.doctor
    return AppointmentResponse(
        id=appointment.id,
        starts_at=availability.starts_at,
        ends_at=availability.ends_at,
        doctor=DoctorSummary(full_name=doctor.full_name, specialty=doctor.specialty),
    )
