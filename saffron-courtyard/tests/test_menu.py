from datetime import datetime
from decimal import Decimal

import pytest

from restaurant_agent.knowledge import load_kb, load_menu
from restaurant_agent.menu import find_item, search_menu
from restaurant_agent.orders import prepare_order, save_order
from restaurant_agent.validation import ValidationError
from conftest import NOW

WHO = dict(name="Ana", email="ana@example.com", address="House 1, Clifton")


def test_menu_loads_23_items_in_four_categories():
    menu = load_menu()
    assert len(menu) == 23 and menu["code"].is_unique
    assert menu.groupby("category").size().tolist() == [5, 7, 7, 4]


@pytest.mark.parametrize("wanted,price", [
    ("M2", 2600), ("r1", 40), ("Chicken karahi", 1400), ("Kheer", 300)])
def test_price_lookup(wanted, price):
    assert Decimal(find_item(wanted)["price"]) == price


def test_search_and_allergens():
    assert {i["code"] for i in search_menu("karahi")} == {"M1", "M2"}
    assert find_item("D2")["allergens"] == "Dairy, nuts"
    assert not any("Dairy" in i["allergens"] or "dairy" in i["allergens"]
                   for i in search_menu(without_allergen="dairy"))
    assert search_menu("sushi") == []


@pytest.mark.parametrize("area,fee", [("Clifton", 100), ("DHA", 150),
                                      ("Saddar", 200), ("PECHS", 250)])
def test_delivery_fees(area, fee):
    draft = prepare_order(**{**WHO, "address": f"House 1, {area}"},
                          items=[("M1", 1)], now=NOW)
    assert (draft.delivery_fee, draft.total) == (fee, 1400 + fee)


def test_minimum_is_before_delivery_fee():
    assert prepare_order(**WHO, items=[("K4", 10)], now=NOW).total == 900  # exactly 800
    with pytest.raises(ValidationError, match="Minimum order"):
        prepare_order(**WHO, items=[("M4", 1)], now=NOW)  # 700 + fee = 800


def test_unlisted_or_ambiguous_area():
    for address in ("House 1, Gulshan", "Clifton Road, Saddar"):
        with pytest.raises(ValidationError):
            prepare_order(**{**WHO, "address": address}, items=[("M1", 1)], now=NOW)


def test_last_order_time(store):
    at = lambda h, m: datetime(2030, 6, 5, h, m)
    draft = prepare_order(**WHO, items=[("M1", 1)], now=at(22, 15))
    for late in (at(22, 16), at(11, 59)):
        with pytest.raises(ValidationError, match="Delivery orders"):
            save_order(store, draft, late)
    assert store.read("orders") == []


def test_table_plan():
    seats = [t["seats"] for t in load_kb()["tables"]]
    assert seats == [2, 2, 2, 4, 4, 4, 4, 6, 6, 10]
