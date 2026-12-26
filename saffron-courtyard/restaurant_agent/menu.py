"""Menu lookup and search over data/menu.csv."""
import re
from decimal import Decimal

from .knowledge import load_menu
from .validation import ValidationError


def format_price(amount: Decimal) -> str:
    return f"Rs {amount:,.0f}" if amount == amount.to_integral_value() else f"Rs {amount:,.2f}"


def _plain(name: str) -> str:
    return " ".join(re.sub(r"\(.*?\)", "", name).split()).lower()


def find_item(code_or_name: str) -> dict:
    """Exact item by code, full name, or name without the portion size."""
    wanted = " ".join(str(code_or_name).split()).lower()
    items = load_menu().to_dict("records")
    for match in (lambda i: i["code"].lower(), lambda i: i["name"].lower(),
                  lambda i: _plain(i["name"])):
        found = [i for i in items if match(i) == wanted]
        if len(found) == 1:
            return found[0]
    raise ValidationError(f"'{code_or_name}' is not on our menu.")


def search_menu(query: str = "", category: str = "", without_allergen: str = "",
                vegetarian_only: bool = False) -> list[dict]:
    """Every word of the query must appear in the code, name or category."""
    menu = load_menu()
    text = (menu["code"] + " " + menu["name"] + " " + menu["category"]).str.lower()
    keep = text.map(lambda t: all(w in t for w in query.lower().split()))
    if category.strip():
        keep &= menu["category"].str.lower().str.contains(category.strip().lower(), regex=False)
    if without_allergen.strip():
        keep &= ~menu["allergens"].str.lower().str.contains(
            without_allergen.strip().lower(), regex=False)
    if vegetarian_only:
        keep &= menu["vegetarian"] == "yes"
    return menu[keep].to_dict("records")


def describe(item: dict) -> str:
    return (f"{item['code']} | {item['category']} | {item['name']} | "
            f"{format_price(Decimal(item['price']))} | allergens: {item['allergens']}"
            f"{' | vegetarian' if item['vegetarian'] == 'yes' else ''}")
