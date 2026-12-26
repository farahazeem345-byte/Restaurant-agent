"""Streamlit chat interface. Run: python -m streamlit run app.py"""
import streamlit as st

from restaurant_agent.agent import build_agent, groq_model
from restaurant_agent.chat import Conversation
from restaurant_agent.config import load_settings
from restaurant_agent.knowledge import load_kb
from restaurant_agent.menu import search_menu
from restaurant_agent.storage import CsvStore, StorageError
from restaurant_agent.validation import restaurant_now

kb = load_kb()
settings = load_settings()
st.set_page_config(page_title=kb["name"], page_icon="🍽️")


@st.cache_resource
def get_store(directory: str) -> CsvStore:  # shared so its lock covers all sessions
    return CsvStore(directory)


def add(role: str, text: str = "", notices=()) -> None:
    st.session_state.log.append({"role": role, "text": text, "notices": list(notices)})


def on_confirm() -> None:
    add("assistant", notices=[st.session_state.chat.confirm()])


def on_cancel() -> None:
    add("assistant", notices=[st.session_state.chat.cancel()])




def show_menu() -> None:
    search, pick = st.columns(2)
    query = search.text_input("Search dishes", placeholder="e.g. chicken or M3")
    category = pick.selectbox(
        "Category", ["All", *dict.fromkeys(i["category"] for i in search_menu())])
    items = search_menu(query, "" if category == "All" else category)
    if not items:
        st.info("No menu item matches.")
    for name in dict.fromkeys(i["category"] for i in items):
        st.subheader(name)
        st.dataframe(
            [{"Code": i["code"], "Dish": i["name"], "Price (Rs)": f"{float(i['price']):,.0f}",
              "Allergens": i["allergens"], "Veg": "✓" if i["vegetarian"] == "yes" else ""}
             for i in items if i["category"] == name],
            hide_index=True, width="stretch")
    st.caption("No dish can be guaranteed allergen-free. Prices include tax.")
    st.subheader("Delivery")
    st.dataframe(
        [{"Area": area, "Fee (Rs)": d["fee"], "Estimated time": d["time"]}
         for area, d in kb["delivery_areas"].items()], hide_index=True, width="stretch")
    st.caption(f"Minimum order Rs {kb['minimum_order']} before the delivery fee.")


with st.sidebar:
    view = st.radio("View", ["Chat", "Menu"])
    st.header("Opening hours")
    for day, hours in kb["hours"].items():
        st.markdown(f"{day.title()}: {'–'.join(hours)}")
    st.caption(f"Pakistan time. Last delivery order {kb['last_delivery_order']}, "
               f"last reservation start {kb['last_reservation_start']}.")

st.title(f"🍽️ {kb['name']}")

if view == "Menu":
    show_menu()
    st.stop()

if not settings.api_key:
    st.error("GROQ_API_KEY is missing. Copy .env.example to .env, add your key "
             "and restart the app.")
    st.stop()

if "chat" not in st.session_state:
    try:
        store = get_store(str(settings.data_dir))
    except StorageError as error:
        st.error(str(error))
        st.stop()
    st.session_state.chat = Conversation(build_agent(groq_model(settings)), store,
                                         clock=restaurant_now)
    st.session_state.log = []
    add("assistant", "Welcome! I can answer questions, take delivery orders, "
                     "book tables and record complaints.")

chat: Conversation = st.session_state.chat

if prompt := st.chat_input("Type your message", max_chars=1000):
    add("user", prompt)
    with st.spinner("Thinking..."):
        reply, notices = chat.send(prompt)
    add("assistant", reply, notices)


def money(text: str) -> str:
    return text.replace("$", "\\$")  # stop Streamlit reading prices as LaTeX


for entry in st.session_state.log:
    with st.chat_message(entry["role"]):
        for kind, text in entry["notices"]:
            {"success": st.success, "error": st.error, "info": st.info}[kind](money(text))
        if entry["text"]:
            if entry["role"] == "user":
                st.text(entry["text"])
            else:
                st.markdown(money(entry["text"]))

if chat.pending:
    with st.container(border=True):
        # keep customer text from becoming Markdown links or images
        summary = money(chat.pending.summary()).replace("[", "\\[")
        st.markdown(summary)
        st.caption("Nothing is saved until you confirm (button, or type “confirm”).")
        left, right = st.columns(2)
        left.button("Confirm", type="primary", on_click=on_confirm, width="stretch")
        right.button("Cancel", on_click=on_cancel, width="stretch")
