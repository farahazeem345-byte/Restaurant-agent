import csv

import pytest

from restaurant_agent.complaints import file_complaint
from restaurant_agent.orders import prepare_order, save_order
from restaurant_agent.reservations import prepare_reservation, save_reservation
from restaurant_agent.storage import SCHEMAS
from restaurant_agent.validation import ValidationError
from conftest import NOW

ORDER = dict(name="Ana Test", email="ana@example.com", address="House 3, DHA",
             items=[("m3", 2), ("Garlic naan", 1)], now=NOW)


def book(store, time="19:00", size=2, date="2030-06-06", now=NOW):
    draft = prepare_reservation(store, "Bo Test", "bo@example.com", date, time, size, now)
    return save_reservation(store, draft, now)


def test_normal_order_total_and_saved_row(store):
    draft = prepare_order(**ORDER)
    assert (draft.subtotal, draft.delivery_fee, draft.total) == (1280, 150, 1430) and draft.quantity == 3
    assert store.read("orders") == []  # preparing never saves
    order_id = save_order(store, draft, NOW)
    [row] = store.read("orders")
    assert row["order_id"] == order_id and row["total"] == "1430"


def test_csv_headers_match_assignment(store):
    for table, fields in SCHEMAS.items():
        with (store.directory / f"{table}.csv").open() as handle:
            assert next(csv.reader(handle)) == fields


def test_order_ids_are_unique(store):
    draft = prepare_order(**ORDER)
    assert len({save_order(store, draft, NOW) for _ in range(20)}) == 20


@pytest.mark.parametrize("change", [
    {"email": "not-an-email"}, {"email": "a..b@example.com"}, {"name": "  "},
    {"address": "9 Nowhere Road"}, {"items": []}, {"items": [("Sushi", 1)]},
    {"items": [("Z9", 1)]},
    {"items": [("M3", 0)]}, {"items": [("M3", -2)]},
    {"items": [("M3", 21)]}, {"items": [("M3", 1.5)]},
    {"items": [("M3", 15), ("Chicken biryani", 15)]},
])
def test_invalid_order_inputs(change):
    with pytest.raises(ValidationError):
        prepare_order(**{**ORDER, **change})


@pytest.mark.parametrize("date,time,size", [
    ("2030-06-04", "19:00", 2),  # past date
    ("2030-06-05", "12:30", 2),  # past time today
    ("2030-02-30", "19:00", 2),  # not a real date
    ("2030-06-06", "7pm", 2),    # bad time format
    ("2030-06-06", "11:30", 2),  # before opening
    ("2030-06-06", "21:31", 2),  # would end after closing
    ("2030-06-07", "13:00", 2),  # Friday opens at 14:00
    ("2030-12-01", "19:00", 2),  # too far ahead
    ("2030-06-06", "19:00", 0), ("2030-06-06", "19:00", 11),
])
def test_invalid_reservations(store, date, time, size):
    with pytest.raises(ValidationError):
        book(store, time, size, date)
    assert store.read("reservations") == []


def test_last_slot_and_smallest_table(store):
    assert book(store, "21:30", 3)[1] == 4


def test_no_double_booking_and_suggestion(store):
    assert book(store, "19:00", 10)[1] == 10
    with pytest.raises(ValidationError, match="2030-06-06 at 20:30"):
        book(store, "19:30", 10)
    assert book(store, "20:30", 10)[1] == 10  # back-to-back is allowed
    assert book(store, "17:30", 10)[1] == 10


def test_confirm_rechecks_availability(store):
    first = prepare_reservation(store, "A", "a@example.com", "2030-06-06", "19:00", 10, NOW)
    second = prepare_reservation(store, "B", "b@example.com", "2030-06-06", "19:00", 10, NOW)
    save_reservation(store, first, NOW)
    with pytest.raises(ValidationError, match="No table"):
        save_reservation(store, second, NOW)
    assert len(store.read("reservations")) == 1


def test_complaint_flow(store):
    order_id = save_order(store, prepare_order(**ORDER), NOW)
    first = file_complaint(store, order_id.lower(), "ANA@example.com", "Cold food", NOW)
    assert file_complaint(store, order_id, "ana@example.com", "Cold food", NOW) == first
    [row] = store.read("complaints")
    assert row["status"] == "open" and row["order_id"] == order_id


def test_wrong_order_id_or_email_rejected(store):
    order_id = save_order(store, prepare_order(**ORDER), NOW)
    for bad_id, email in [("ORD-00000000", "ana@example.com"), (order_id, "eve@example.com")]:
        with pytest.raises(ValidationError, match="No order matches"):
            file_complaint(store, bad_id, email, "Cold", NOW)
    assert store.read("complaints") == []


def test_formula_injection_is_neutralised(store):
    save_order(store, prepare_order(**{**ORDER, "name": "=HYPERLINK(1)"}), NOW)
    assert store.read("orders")[0]["name"].startswith("'=")
