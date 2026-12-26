"""Offline tests: a scripted model stands in for the LLM."""
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from restaurant_agent.agent import REFUSAL, build_agent
from restaurant_agent.chat import Conversation, trim_history
from conftest import NOW

ORDER_ARGS = {"name": "Ana", "email": "ana@example.com", "address": "House 3, Clifton",
              "items": [{"item": "M3", "quantity": 2}]}


def scripted(tool=None, args=None, reply="ok", seen=None):
    def respond(messages, info):
        if seen is not None:
            seen.append(info)
        returned = any(isinstance(p, ToolReturnPart) for p in messages[-1].parts)
        if tool and not returned:
            return ModelResponse(parts=[ToolCallPart(tool, args)])
        return ModelResponse(parts=[TextPart(reply)])
    return FunctionModel(respond)


def chat(store, model):
    return Conversation(build_agent(model), store, clock=lambda: NOW)


def test_order_saved_only_after_confirm(store):
    c = chat(store, scripted("prepare_order", ORDER_ARGS))
    c.send("two biryani please")
    assert c.pending and store.read("orders") == []
    _, [(kind, text)] = c.send("Confirm")
    [row] = store.read("orders")
    assert kind == "success" and row["order_id"] in text and c.pending is None
    assert c.confirm()[0] == "error" and len(store.read("orders")) == 1


def test_vague_yes_does_not_save_and_cancel_discards(store):
    c = chat(store, scripted("prepare_order", ORDER_ARGS))
    c.send("order")
    c.send("yes")
    assert store.read("orders") == []
    c.cancel()
    assert c.pending is None and store.read("orders") == []


def test_reservation_through_agent(store):
    args = {"name": "Bo", "email": "bo@example.com", "date": "2030-06-06",
            "start_time": "19:00", "party_size": 2}
    c = chat(store, scripted("prepare_reservation", args))
    c.send("book")
    kind, text = c.confirm()
    assert kind == "success" and store.read("reservations")[0]["reservation_id"] in text


def test_tool_error_reaches_ui(store):
    c = chat(store, scripted("prepare_order", {**ORDER_ARGS, "email": "bad"}))
    _, notices = c.send("order")
    assert c.pending is None and "valid email" in notices[0][1]


def test_off_topic_configuration(store):
    """Checks the rules sent to the model. Real refusal behaviour: test_live.py."""
    seen = []
    c = chat(store, scripted(reply=REFUSAL, seen=seen))
    reply, notices = c.send("Who won the football match?")
    assert reply == REFUSAL and not notices and c.pending is None
    assert REFUSAL in seen[0].instructions
    assert sorted(t.name for t in seen[0].function_tools) == [
        "find_menu_items", "prepare_order", "prepare_reservation", "submit_complaint"]


def test_api_failure_is_friendly(store):
    def boom(messages, info):
        raise ConnectionError("secret detail")
    _, [(kind, text)] = chat(store, FunctionModel(boom)).send("hi")
    assert kind == "error" and "secret" not in text


def test_history_is_trimmed_at_turn_boundaries(store):
    c = chat(store, scripted("prepare_order", ORDER_ARGS))
    for i in range(12):
        c.send(f"message {i}")
    assert len(trim_history(c.history)) == len(c.history) == 8 * 4
