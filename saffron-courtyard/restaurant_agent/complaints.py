"""Complaints linked to an existing order owned by the person complaining."""
from datetime import datetime

from .storage import CsvStore
from .validation import ValidationError, clean_text, validate_email


def file_complaint(store: CsvStore, order_id: str, email: str,
                   description: str, now: datetime) -> str:
    order_id = clean_text(order_id, "Order ID", 40).upper()
    email = validate_email(email)
    description = clean_text(description, "Complaint description", 1000)
    with store.lock:
        owned = any(r["order_id"] == order_id and r["email"].lstrip("'").lower() == email
                    for r in store.read("orders"))
        if not owned:  # same message either way, so IDs cannot be probed
            raise ValidationError("No order matches that Order ID and email.")
        for row in store.read("complaints"):
            if row["order_id"] == order_id and row["description"].lstrip("'") == description.lstrip("'"):
                return row["complaint_id"]
        complaint_id = store.new_id("complaints", "CMP")
        store.append("complaints", {
            "complaint_id": complaint_id, "order_id": order_id,
            "description": description, "status": "open",
            "created_at": now.isoformat(timespec="seconds"),
        })
    return complaint_id
