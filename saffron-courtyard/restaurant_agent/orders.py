"""Food orders: build a draft, then save it only after confirmation."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from .knowledge import load_kb
from .menu import find_item, format_price
from .storage import CsvStore
from .validation import (ValidationError, clean_text, delivery_area, validate_address,
                         validate_email, validate_order_time, validate_quantity)


@dataclass(frozen=True)
class OrderDraft:
    name: str
    email: str
    address: str
    lines: tuple[tuple[str, str, int, Decimal], ...]  # code, item, quantity, unit price
    delivery_fee: Decimal

    @property
    def quantity(self) -> int:
        return sum(q for _, _, q, _ in self.lines)

    @property
    def subtotal(self) -> Decimal:
        return sum((price * q for _, _, q, price in self.lines), Decimal(0))

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.delivery_fee

    @property
    def items(self) -> str:
        return "; ".join(f"{q}x {code} {name}" for code, name, q, _ in self.lines)

    def summary(self) -> str:
        lines = "\n".join(
            f"- {q} x {name} ({code}) @ {format_price(price)} = {format_price(price * q)}"
            for code, name, q, price in self.lines)
        return (f"**Order summary**\n\n{lines}\n\nSubtotal: {format_price(self.subtotal)}  \n"
                f"Delivery fee: {format_price(self.delivery_fee)}  \n"
                f"**Total: {format_price(self.total)}** (cash on delivery)\n\n"
                f"- Name: {self.name}\n- Email: {self.email}\n- Deliver to: {self.address}")


def prepare_order(name: str, email: str, address: str,
                  items: list[tuple[str, int]], now: datetime) -> OrderDraft:
    """items: (item code or exact name, quantity)."""
    validate_order_time(now)
    if not items:
        raise ValidationError("Choose at least one menu item.")
    chosen: dict[str, tuple[dict, int]] = {}
    for wanted, quantity in items:
        item = find_item(wanted)
        total = validate_quantity(quantity) + chosen.get(item["code"], (item, 0))[1]
        chosen[item["code"]] = (item, validate_quantity(total))
    name, email = clean_text(name, "Name", 80), validate_email(email)
    address = validate_address(address)
    kb = load_kb()
    draft = OrderDraft(
        name, email, address,
        tuple((c, i["name"], q, Decimal(i["price"])) for c, (i, q) in chosen.items()),
        Decimal(kb["delivery_areas"][delivery_area(address)]["fee"]))
    minimum = Decimal(kb["minimum_order"])
    if draft.subtotal < minimum:
        raise ValidationError(
            f"Minimum order is {format_price(minimum)} before the delivery fee; "
            f"yours is {format_price(draft.subtotal)}.")
    return draft


def save_order(store: CsvStore, draft: OrderDraft, now: datetime) -> str:
    validate_order_time(now)
    with store.lock:
        order_id = store.new_id("orders", "ORD")
        store.append("orders", {
            "order_id": order_id, "name": draft.name, "email": draft.email,
            "address": draft.address, "items": draft.items,
            "quantity": draft.quantity, "total": draft.total,
            "status": "confirmed", "created_at": now.isoformat(timespec="seconds"),
        })
    return order_id
