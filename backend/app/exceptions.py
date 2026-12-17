from datetime import datetime


class SlotUnavailableError(Exception):
    """No free doctor at the requested start time."""

    def __init__(self, starts_at: datetime) -> None:
        self.starts_at = starts_at
        super().__init__(f"No free doctor at {starts_at.isoformat()}")
