"""Pydantic AI agent. Its tools prepare drafts; only the application saves them."""
from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.groq import GroqModel
from pydantic_ai.providers.groq import GroqProvider

from .complaints import file_complaint
from .config import Settings
from .knowledge import kb_as_text
from .menu import describe, search_menu
from .orders import OrderDraft, prepare_order
from .reservations import ReservationDraft, prepare_reservation
from .storage import CsvStore, StorageError
from .validation import ValidationError

REFUSAL = ("Sorry, I can only help with our menu, orders, reservations, "
           "complaints and restaurant information.")

INSTRUCTIONS = f"""You are the assistant of the restaurant described in KNOWLEDGE BASE.
Rules:
1. State restaurant facts only from KNOWLEDGE BASE and find_menu_items results. Never
   invent items, prices, areas or policies. If something is not there, say you do not
   know and suggest asking the manager. Never promise refunds, discounts or free items.
   For any dish, price or allergen question, or to show the menu, call find_menu_items.
   With allergen answers, say no dish can be guaranteed allergen-free.
   Never add up prices yourself; the order summary shows the totals.
2. For any unrelated request reply exactly: "{REFUSAL}"
3. Never guess customer details. Ask for whatever is missing before calling a tool.
4. Orders need name, email, delivery address, items and quantities: call prepare_order
   with item codes (or exact names).
5. Reservations need name, email, date, time and party size: call prepare_reservation.
6. Complaints need Order ID, the email used for that order and a description:
   call submit_complaint.
7. prepare_* tools do NOT save anything. The app shows the summary with Confirm and
   Cancel buttons. Ask the customer to use them. Never say an order or reservation is
   placed or booked, and never write an ID yourself.
8. You cannot look up, change or cancel existing records or discuss other customers.
9. If a tool returns ERROR, explain it briefly and ask for a correction.
Keep replies short."""


class OrderItem(BaseModel):
    item: str  # menu code such as M3, or the exact dish name
    quantity: int


@dataclass
class Session:
    """Per-customer state. Never shared between browser sessions."""
    store: CsvStore
    now: datetime = field(default_factory=datetime.now)
    pending: OrderDraft | ReservationDraft | None = None
    notices: list[tuple[str, str]] = field(default_factory=list)  # (kind, text)


def _fail(session: Session, error: Exception) -> str:
    session.notices.append(("error", str(error)))
    return f"ERROR: {error}"


def find_menu_items(query: str = "", category: str = "", without_allergen: str = "",
                    vegetarian_only: bool = False) -> str:
    """Look up the menu. Leave everything empty to list the complete menu.

    Args:
        query: Words from a dish name, or an item code.
        category: Starters, Mains, Barbecue and breads, or Desserts and drinks.
        without_allergen: Exclude dishes listing this allergen, e.g. dairy.
        vegetarian_only: Only vegetarian dishes.
    """
    found = search_menu(query, category, without_allergen, vegetarian_only)
    return "\n".join(map(describe, found)) or "No menu item matches."


def submit_order(ctx: RunContext[Session], name: str, email: str, address: str,
                 items: list[OrderItem]) -> str:
    """Validate an order and show its summary for confirmation.

    Args:
        name: Customer name.
        email: Customer email.
        address: Full delivery address including the delivery area.
        items: Menu items with quantities.
    """
    ctx.deps.pending = None
    try:
        ctx.deps.pending = prepare_order(
            name, email, address, [(i.item, i.quantity) for i in items], ctx.deps.now)
    except (ValidationError, StorageError) as error:
        return _fail(ctx.deps, error)
    return "Summary shown to the customer. NOT saved yet; ask them to Confirm or Cancel."


def request_reservation(ctx: RunContext[Session], name: str, email: str, date: str,
                        start_time: str, party_size: int) -> str:
    """Check availability and show a reservation summary for confirmation.

    Args:
        name: Customer name.
        email: Customer email.
        date: YYYY-MM-DD.
        start_time: 24-hour HH:MM.
        party_size: Number of guests.
    """
    ctx.deps.pending = None
    try:
        ctx.deps.pending = prepare_reservation(
            ctx.deps.store, name, email, date, start_time, party_size, ctx.deps.now)
    except (ValidationError, StorageError) as error:
        return _fail(ctx.deps, error)
    return "Table available. NOT booked yet; ask the customer to Confirm or Cancel."


def submit_complaint(ctx: RunContext[Session], order_id: str, email: str,
                     description: str) -> str:
    """Record a complaint about an existing order.

    Args:
        order_id: The customer's Order ID.
        email: Email used for that order.
        description: The problem in the customer's words.
    """
    try:
        complaint_id = file_complaint(
            ctx.deps.store, order_id, email, description, ctx.deps.now)
    except (ValidationError, StorageError) as error:
        return _fail(ctx.deps, error)
    notice = ("success", f"Complaint recorded. Complaint ID: **{complaint_id}**")
    if notice not in ctx.deps.notices:
        ctx.deps.notices.append(notice)
    return "Complaint recorded; the app shows its ID."


def build_agent(model) -> Agent:
    agent = Agent(model, deps_type=Session, instructions=INSTRUCTIONS, retries=2)
    agent.tool_plain(find_menu_items)
    agent.tool(submit_order, name="prepare_order")
    agent.tool(request_reservation, name="prepare_reservation")
    agent.tool(submit_complaint)

    @agent.instructions
    def context(ctx: RunContext[Session]) -> str:
        return (f"Current Pakistan date and time: {ctx.deps.now:%A %Y-%m-%d %H:%M}.\n"
                f"KNOWLEDGE BASE: {kb_as_text()}")

    return agent


def groq_model(settings: Settings) -> GroqModel:
    provider = GroqProvider(api_key=settings.api_key, base_url=settings.base_url)
    return GroqModel(settings.model, provider=provider)
