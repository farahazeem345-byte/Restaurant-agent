# AI Restaurant Agent

Chat assistant for a fictional restaurant, Saffron Courtyard: menu questions,
delivery orders, table reservations and complaints.
Built with Python, Pydantic AI, Streamlit, Groq and CSV storage.

## Installation (Windows PowerShell)

Requires Python 3.10 or newer and a Groq API key.

```powershell
cd restaurant-agent
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env        # set GROQ_API_KEY, then save
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open http://localhost:8501. These commands need no script activation.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
# Optional: real-model checks (uses your Groq quota)
$env:RUN_LIVE="1"; .\.venv\Scripts\python.exe -m pytest tests/test_live.py -v
Remove-Item Env:RUN_LIVE
```

Offline tests use a scripted model. They cover normal orders, invalid inputs,
double booking, wrong Order ID and the off-topic rules. Only the live tests show
how the real model behaves.

## Architecture

```
app.py                     Streamlit UI
restaurant_agent/
  chat.py                  history, pending draft, confirm/cancel
  agent.py                 Pydantic AI agent, instructions and tools
  menu.py  orders.py  reservations.py  complaints.py    business rules
  validation.py  storage.py  knowledge.py  config.py
data/menu.csv              23 menu items, prices, allergens
data/restaurant_info.json  hours, tables, areas, fees, policies
data/{orders,reservations,complaints}.csv   live records (git-ignored)
samples/*.csv              fictional example rows
tests/
```

Flow: the model collects details and calls a tool. The tool validates them and
creates a **draft**. Only the Confirm button (or typing `confirm`) saves it, so
the model cannot place an order by itself. Totals and IDs come from code.

Edit `data/menu.csv` or `data/restaurant_info.json` to change restaurant information.

Delivery orders are accepted from opening time to 22:15 Pakistan time. Minimum Rs 800
before the area delivery fee. Use the sidebar to switch between Chat and Menu.

## Privacy and security

- The model has no tool that reads back records.
- A complaint needs the Order ID **and** the matching email.
- IDs are random; CSV cells that look like spreadsheet formulas are escaped.
- API keys stay in `.env` (git-ignored).
- Chat text, including name, email and address, is sent to the model provider.

## Limitations

- CSV locking protects one running app process, not several.
- No online payment, login, or order/reservation changes.
- Email is checked for format only, not ownership.
- All times are Pakistan time (UTC+5).
- The 24-hour complaint window is stated to customers but not enforced.
- Off-topic refusal and "answer only from the knowledge base" are instructions to
  the model, so they are not guaranteed.

## Screenshots

With the app running and a real key, press `Win+Shift+S` and save these into
`screenshots/`, using fictional details:

| File | Show |
|---|---|
| `order_summary.png` | Summary with Confirm and Cancel |
| `order_confirmed.png` | Order ID |
| `reservation.png` | Reservation ID |
| `complaint.png` | Complaint ID |
| `off_topic.png` | Refusal of an unrelated question |

Then add them here, for example `![Order](screenshots/order_confirmed.png)`.

## Publish to GitHub

```powershell
git init
git add .
git status          # .env must NOT be listed
git commit -m "AI restaurant agent"
git branch -M main
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main
```
