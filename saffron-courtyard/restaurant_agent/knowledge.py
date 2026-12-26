"""Read-only access to the restaurant knowledge base (read fresh, so edits apply)."""
import json
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
INFO_PATH = DATA / "restaurant_info.json"
MENU_PATH = DATA / "menu.csv"
MENU_COLUMNS = ["code", "name", "category", "price", "allergens", "vegetarian"]


def load_kb() -> dict:
    return json.loads(INFO_PATH.read_text(encoding="utf-8"))


def load_menu() -> pd.DataFrame:
    """All columns as text, so prices convert exactly to Decimal."""
    menu = pd.read_csv(MENU_PATH, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if list(menu.columns) != MENU_COLUMNS or menu.empty:
        raise ValueError(f"menu.csv must have the columns {', '.join(MENU_COLUMNS)}.")
    if menu["code"].str.upper().duplicated().any():
        raise ValueError("menu.csv has duplicate item codes.")
    if not menu["price"].str.fullmatch(r"\d+(\.\d{1,2})?").all():
        raise ValueError("menu.csv has an invalid price.")
    return menu


def kb_as_text() -> str:
    return json.dumps(load_kb(), separators=(",", ":"))
