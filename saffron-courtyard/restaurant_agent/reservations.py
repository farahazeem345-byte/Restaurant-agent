"""Table reservations with 90-minute slots and no double booking."""
from dataclasses import dataclass
from datetime import datetime, timedelta

from .knowledge import load_kb
from .storage import CsvStore
from .validation import (BOOKING_HORIZON_DAYS, RESERVATION_LENGTH, ValidationError,
                         clean_text, opening_window, validate_email, validate_slot)

SEARCH_DAYS = 14
STEP = timedelta(minutes=30)


@dataclass(frozen=True)
class ReservationDraft:
    name: str
    email: str
    start: datetime
    party_size: int

    def summary(self) -> str:
        return (f"**Reservation summary**\n\n- {self.start:%A, %Y-%m-%d} at "
                f"{self.start:%H:%M} (90 minutes)\n- Guests: {self.party_size}\n"
                f"- Name: {self.name}\n- Email: {self.email}")


def find_table(store: CsvStore, start: datetime, party_size: int) -> int | None:
    """Smallest free table with enough seats, or None."""
    busy = set()
    for row in store.read("reservations"):
        if row["status"] != "confirmed":
            continue
        other = datetime.fromisoformat(f"{row['date']}T{row['start_time']}")
        if start < other + RESERVATION_LENGTH and other < start + RESERVATION_LENGTH:
            busy.add(int(row["table_no"]))
    fits = sorted((t["seats"], t["table_no"]) for t in load_kb()["tables"]
                  if t["seats"] >= party_size and t["table_no"] not in busy)
    return fits[0][1] if fits else None


def suggest_time(store: CsvStore, wanted: datetime, party_size: int,
                 now: datetime) -> datetime | None:
    """Nearest free start on the same day, otherwise on a later day."""
    last_day = now.date() + timedelta(days=BOOKING_HORIZON_DAYS)
    for offset in range(SEARCH_DAYS + 1):
        day = wanted.date() + timedelta(days=offset)
        window = opening_window(day) if day <= last_day else None
        if window is None:
            continue
        slot, closes = window
        target = datetime.combine(day, wanted.time())
        slots = []
        while slot + RESERVATION_LENGTH <= closes:
            slots.append(slot)
            slot += STEP
        for slot in sorted(slots, key=lambda s: (abs(s - target), s)):
            if slot > now and find_table(store, slot, party_size) is not None:
                return slot
    return None


def _unavailable(store, start, party_size, now) -> ValidationError:
    other = suggest_time(store, start, party_size, now)
    hint = (f" The nearest available time is {other:%Y-%m-%d} at {other:%H:%M}."
            if other else " Please try a different date.")
    return ValidationError(f"No table is free at that time.{hint}")


def prepare_reservation(store: CsvStore, name: str, email: str, date_text: str,
                        time_text: str, party_size: int, now: datetime) -> ReservationDraft:
    name = clean_text(name, "Name", 80)
    email = validate_email(email)
    largest = max(t["seats"] for t in load_kb()["tables"])
    if not 1 <= party_size <= largest:
        raise ValidationError(
            f"Party size must be between 1 and {largest}. "
            "For larger parties, please contact the manager.")
    start = validate_slot(date_text, time_text, now)
    if find_table(store, start, party_size) is None:
        raise _unavailable(store, start, party_size, now)
    return ReservationDraft(name, email, start, party_size)


def save_reservation(store: CsvStore, draft: ReservationDraft,
                     now: datetime) -> tuple[str, int]:
    with store.lock:  # re-check: time may have passed or the table may be taken
        validate_slot(f"{draft.start:%Y-%m-%d}", f"{draft.start:%H:%M}", now)
        table_no = find_table(store, draft.start, draft.party_size)
        if table_no is None:
            raise _unavailable(store, draft.start, draft.party_size, now)
        reservation_id = store.new_id("reservations", "RES")
        store.append("reservations", {
            "reservation_id": reservation_id, "name": draft.name, "email": draft.email,
            "date": f"{draft.start:%Y-%m-%d}", "start_time": f"{draft.start:%H:%M}",
            "party_size": draft.party_size, "table_no": table_no, "status": "confirmed",
        })
    return reservation_id, table_no
