import streamlit as st
import pandas as pd
from supabase import create_client, Client
import datetime as dt

PURCHASE_TABLE = "purchase"   # change to "purchases" if that is the exact name in Supabase
PARTY_TABLE = 'parties'
EXPENSE_TABLE = 'expences'

#database config

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

#app config

st.header("💼 Shiv Enterprise Business Management", text_alignment="center")
st.text("This application helps you to manage your business by providing you the services to manage items, parties, purchases, sales, expences, etc. This app aso gives you the overview or your business")
st.divider()
st.subheader("📊 Profit and Loss")

col1, col2 = st.columns(2)

sales_list = sb.table('sales').select('*').execute().data
purchase_list = sb.table(PURCHASE_TABLE).select('*').execute().data
party_list = sb.table(PARTY_TABLE).select('*').execute().data
expense_list = sb.table(EXPENSE_TABLE).select('*').execute().data

total_receive = 0
total_pay = 0

for party in party_list:
    if party['pay_receive'] == 'receive':
        total_receive += abs(party['balance'])
    elif party['pay_receive'] == 'pay':
        total_pay += abs(party['balance'])


col1.metric("Receivable", total_receive, delta="Remains to Receive", delta_color='green', delta_arrow="down", help="Amount not received, customers/parties owe the amount to you")
col2.metric("Payable", total_pay, delta="Remains to Pay", delta_color='red', delta_arrow='up', help="Amount not payed, you owe the amount to customers/parties ")

# ---------- graph ----------
# default range = first record date to last record date (or today if there is no data)
all_dates = [
    dt.date.fromisoformat(r['created_at'][:10])
    for r in sales_list + purchase_list + expense_list
    if r.get('created_at')
]
default_start = min(all_dates) if all_dates else dt.date.today()
default_end = max(all_dates) if all_dates else dt.date.today()

datecol1, datecol2 = st.columns(2)
with datecol1:
    stdate = st.date_input("Starting Date", value=default_start)

with datecol2:
    eddate = st.date_input("Ending Date", value=default_end)

if stdate > eddate:
    st.error("Starting date must be on or before the ending date.")
    st.stop()

# one entry per day in range, plus one padding day on each side
step = dt.timedelta(days=1)
days = []
day = stdate - step
while day <= eddate + step:
    days.append(day)
    day += step

def split_by_day(rows):
    """Returns two dicts {date: total}: normal rows (return False) and returned rows (return True)."""
    normal = {d: 0 for d in days}
    returned = {d: 0 for d in days}
    for r in rows:
        d = dt.date.fromisoformat(r['created_at'][:10])
        if stdate <= d <= eddate:
            if r['return']:
                returned[d] += r['amount']
            else:
                normal[d] += r['amount']
    return normal, returned

def expenses_by_day(rows):
    """Returns {date: total expence amount}."""
    totals = {d: 0 for d in days}
    for r in rows:
        if not r.get('created_at'):
            continue
        d = dt.date.fromisoformat(r['created_at'][:10])
        if stdate <= d <= eddate:
            totals[d] += r['amount'] or 0
    return totals

sales_by_day, sales_ret_by_day = split_by_day(sales_list)
purch_by_day, purch_ret_by_day = split_by_day(purchase_list)
expense_by_day = expenses_by_day(expense_list)

chart_df = pd.DataFrame(
    {
        "Sales": [sales_by_day[d] for d in days],
        "Sales Returns": [sales_ret_by_day[d] for d in days],
        "Purchases": [purch_by_day[d] for d in days],
        "Purchase Returns": [purch_ret_by_day[d] for d in days],
        "Expences": [expense_by_day[d] for d in days],
    },
    index=pd.to_datetime(days),
)

# Sales - sales returns - purchases + purchase returns - expences (money in minus money out)
chart_df["Net"] = (
    chart_df["Sales"] - chart_df["Sales Returns"]
    - chart_df["Purchases"] + chart_df["Purchase Returns"]
    - chart_df["Expences"]
)

st.line_chart(
    chart_df,
    color=["#2e7d32", "#d32f2f", "#f57c00", "#7b1fa2", "#795548", "#1976d2"],
    # green, red, orange, purple, brown, blue
    x_label="Date",
    y_label="Amount (₹)",
)

#part 2

st.subheader("Previous Transactions")

def latest(rows, n=5):
    """Newest n rows first (sorted by date, then id). Works even with fewer than n rows."""
    return sorted(rows, key=lambda r: (r['created_at'], r['id']), reverse=True)[:n]

st.text('Sales')
latest_sales = latest(sales_list)
if latest_sales:
    st.dataframe(pd.DataFrame(latest_sales), hide_index=True)
else:
    st.info("No sales yet.")

st.text('Purchases')
latest_purchases = latest(purchase_list)
if latest_purchases:
    st.dataframe(pd.DataFrame(latest_purchases), hide_index=True)
else:
    st.info("No purchases yet.")
