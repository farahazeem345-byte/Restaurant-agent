"""Headless UI tests with Streamlit's AppTest."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_missing_key_shows_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception and "GROQ_API_KEY" in app.error[0].value


def test_chat_order_confirm_shows_order_id(monkeypatch, tmp_path):
    import restaurant_agent.agent as agent_module
    import restaurant_agent.validation as validation
    from conftest import NOW
    from test_agent import ORDER_ARGS, scripted

    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(agent_module, "groq_model",
                        lambda settings: scripted("prepare_order", ORDER_ARGS))
    monkeypatch.setattr(validation, "restaurant_now", lambda: NOW)
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.chat_input[0].set_value("two biryani").run()
    assert not app.exception and [b.label for b in app.button] == ["Confirm", "Cancel"]
    app.button[0].click().run()
    assert not app.exception and "Order ID: **ORD-" in app.success[0].value
    assert len(app.button) == 0


def test_menu_view_works_without_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    app = AppTest.from_file(APP, default_timeout=30).run()
    app.radio[0].set_value("Menu").run()
    assert not app.exception and not app.error
    assert sum(len(t.value) for t in app.dataframe[:4]) == 23
