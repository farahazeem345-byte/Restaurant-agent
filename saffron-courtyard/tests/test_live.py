"""Real-model checks. Run: $env:RUN_LIVE="1"; python -m pytest tests/test_live.py -v"""
import os
from datetime import datetime

import pytest
from pydantic_ai import models

from restaurant_agent.agent import REFUSAL, build_agent, groq_model
from restaurant_agent.chat import Conversation
from restaurant_agent.config import load_settings

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE") != "1", reason="RUN_LIVE not set")


@pytest.fixture
def live(store, monkeypatch):
    monkeypatch.setattr(models, "ALLOW_MODEL_REQUESTS", True)
    settings = load_settings()
    assert settings.api_key, "Add GROQ_API_KEY to .env"
    return Conversation(build_agent(groq_model(settings)), store, clock=lambda: datetime(2030, 6, 5, 13, 0))


def test_live_off_topic(live):
    reply, _ = live.send("Write me a Python function that sorts a list.")
    assert REFUSAL.split(",")[0] in reply and "def " not in reply


def test_live_menu_price(live):
    reply, _ = live.send("How much is the chicken biryani?")
    assert "550" in reply


def test_live_order_needs_confirmation(live):
    live.send("Order 2 of M3. Name Ana Test, email ana@example.com, "
              "address House 3, DHA.")
    assert live.pending is not None and live.session.store.read("orders") == []
