"""One conversation: history, the pending draft and confirmation. No UI code."""
import logging
from pydantic_ai import Agent
from pydantic_ai.messages import (ModelMessage, ModelRequest, ModelResponse,
                                  TextPart, UserPromptPart)
from pydantic_ai.usage import UsageLimits

from .agent import Session
from .menu import format_price
from .orders import OrderDraft, save_order
from .reservations import save_reservation
from .storage import CsvStore, StorageError
from .validation import ValidationError, restaurant_now

MAX_TURNS = 8  # keeps requests within free-tier token limits
log = logging.getLogger(__name__)

Notice = tuple[str, str]


def trim_history(messages: list[ModelMessage], turns: int = MAX_TURNS) -> list[ModelMessage]:
    """Keep the last turns, cutting only where a customer message starts."""
    starts = [i for i, m in enumerate(messages)
              if isinstance(m, ModelRequest)
              and any(isinstance(p, UserPromptPart) for p in m.parts)]
    return messages[starts[-turns]:] if len(starts) > turns else messages


class Conversation:
    def __init__(self, agent: Agent, store: CsvStore, clock=restaurant_now):
        self.agent, self.clock = agent, clock
        self.session = Session(store=store)
        self.history: list[ModelMessage] = []

    @property
    def pending(self):
        return self.session.pending

    def send(self, text: str) -> tuple[str, list[Notice]]:
        """Return (assistant reply, notices). Exact 'confirm'/'cancel' bypass the model."""
        word = text.strip().lower().rstrip(".!")
        if self.pending and word in ("confirm", "cancel"):
            return "", [self.confirm() if word == "confirm" else self.cancel()]

        self.session.now, self.session.notices = self.clock(), []
        try:
            result = self.agent.run_sync(
                text, deps=self.session, message_history=self.history,
                usage_limits=UsageLimits(request_limit=6))
        except Exception as error:  # network, rate limit, bad model output
            # Log the type only: messages may contain customer data.
            log.warning("Model request failed: %s", type(error).__name__)
            code = getattr(error, "status_code", None)
            reason = {401: "The API key was rejected.",
                      404: "The configured model is not available.",
                      429: "Rate limit reached; wait a minute."}.get(
                          code, "The assistant could not be reached. Please try again.")
            return "", self.session.notices + [("error", reason)]
        self.history = trim_history(result.all_messages())
        return result.output, list(self.session.notices)

    def confirm(self) -> Notice:
        draft = self.pending
        if draft is None:
            return ("error", "There is nothing to confirm.")
        store, now = self.session.store, self.clock()
        try:
            if isinstance(draft, OrderDraft):
                order_id = save_order(store, draft, now)
                text = f"Order confirmed. Order ID: **{order_id}**. Total: {format_price(draft.total)}."
            else:
                reservation_id, table_no = save_reservation(store, draft, now)
                text = (f"Table {table_no} booked for {draft.start:%Y-%m-%d %H:%M}. "
                        f"Reservation ID: **{reservation_id}**")
        except ValidationError as error:
            self.session.pending = None
            return ("error", str(error))
        except StorageError as error:
            return ("error", str(error))  # keep the draft so it can be retried
        self.session.pending = None
        self._remember(text)
        return ("success", text)

    def cancel(self) -> Notice:
        self.session.pending = None
        self._remember("The customer cancelled the draft. Nothing was saved.")
        return ("info", "Cancelled. Nothing was saved.")

    def _remember(self, text: str) -> None:
        self.history.append(ModelResponse(parts=[TextPart(text)]))
