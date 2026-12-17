export type AppointmentSlot = {
  startsAt: string;
  availableDoctors: number;
};

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

export async function fetchSlots(): Promise<AppointmentSlot[]> {
  const response = await fetch(`${API_BASE_URL}/api/slots`);
  if (!response.ok) {
    throw new Error("Could not load available slots.");
  }
  const data: { slots: AppointmentSlot[] } = await response.json();
  return data.slots;
}

export async function bookAppointment(startsAt: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/appointments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ startsAt }),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
}

// The API returns {"detail": "..."} for functional errors (e.g. 409 slot taken).
// Validation errors (422) have a list as detail: show a generic message then.
async function readErrorMessage(response: Response): Promise<string> {
  const fallback = "The appointment could not be booked. Please try again.";
  try {
    const body = await response.json();
    return typeof body.detail === "string" ? body.detail : fallback;
  } catch {
    return fallback;
  }
}
