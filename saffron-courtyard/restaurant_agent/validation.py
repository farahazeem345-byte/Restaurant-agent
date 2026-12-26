"""Input validation. Every function returns a clean value or raises ValidationError."""
import re
from datetime import date, datetime, time, timedelta, timezone

from .knowledge import load_kb

RESERVATION_LENGTH = timedelta(minutes=90)
MAX_QUANTITY = 20
BOOKING_HORIZON_DAYS = 30
_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")


class ValidationError(ValueError):
    """A problem that is safe to show to the customer."""


def clean_text(value: str, label: str, max_length: int = 200) -> str:
    text = " ".join(str(value or "").split())
    if not text:
        raise ValidationError(f"{label} is required.")
    if len(text) > max_length:
        raise ValidationError(f"{label} must be at most {max_length} characters.")
    return text


def validate_email(value: str) -> str:
    email = clean_text(value, "Email", 254).lower()
    if not _EMAIL.match(email) or ".." in email:
        raise ValidationError("Please enter a valid email address.")
    return email


def validate_quantity(value) -> int:
    if isinstance(value, bool) or not str(value).strip().isdigit():
        raise ValidationError("Quantity must be a whole number.")
    quantity = int(str(value).strip())
    if not 1 <= quantity <= MAX_QUANTITY:
        raise ValidationError(f"Quantity must be between 1 and {MAX_QUANTITY}.")
    return quantity


def delivery_area(address: str) -> str:
    """The one delivery area named in the address."""
    areas = load_kb()["delivery_areas"]
    found = [a for a in areas if re.search(rf"\b{re.escape(a)}\b", address, re.I)]
    if len(found) != 1:
        raise ValidationError(
            f"Name exactly one delivery area in the address: {', '.join(areas)}. "
            "We do not deliver elsewhere.")
    return found[0]


def validate_address(value: str) -> str:
    address = clean_text(value, "Delivery address")
    delivery_area(address)
    return address


def restaurant_now() -> datetime:
    """Current time at the restaurant, whatever the computer's time zone."""
    offset = timezone(timedelta(hours=load_kb()["utc_offset_hours"]))
    return datetime.now(offset).replace(tzinfo=None)


def validate_order_time(now: datetime) -> None:
    opens, _ = opening_window(now.date())
    last = datetime.combine(now.date(), parse_time(load_kb()["last_delivery_order"]))
    if not opens <= now <= last:
        raise ValidationError(
            f"Delivery orders are taken today from {opens:%H:%M} to {last:%H:%M} "
            "Pakistan time.")


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError("Date must be a real date in YYYY-MM-DD format.") from None


def parse_time(value: str) -> time:
    try:
        return datetime.strptime(str(value).strip(), "%H:%M").time()
    except ValueError:
        raise ValidationError("Time must be in 24-hour HH:MM format.") from None


def opening_window(day: date) -> tuple[datetime, datetime] | None:
    hours = load_kb()["hours"][day.strftime("%A").lower()]
    if hours is None:
        return None
    opens, closes = (datetime.combine(day, parse_time(h)) for h in hours)
    return opens, closes


def validate_slot(date_text: str, time_text: str, now: datetime) -> datetime:
    """Check a requested reservation start and return it."""
    day = parse_date(date_text)
    start = datetime.combine(day, parse_time(time_text))
    if start <= now:
        raise ValidationError("That date and time is in the past.")
    if (day - now.date()).days > BOOKING_HORIZON_DAYS:
        raise ValidationError(
            f"Reservations open up to {BOOKING_HORIZON_DAYS} days in advance."
        )
    window = opening_window(day)
    if window is None:
        raise ValidationError(f"We are closed on {day.strftime('%A')}s.")
    opens, closes = window
    if start < opens or start + RESERVATION_LENGTH > closes:
        raise ValidationError(
            f"On {day.isoformat()} a 90-minute booking must start between "
            f"{opens:%H:%M} and {closes - RESERVATION_LENGTH:%H:%M}."
        )
    return start
