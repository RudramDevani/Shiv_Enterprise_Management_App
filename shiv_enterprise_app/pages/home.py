import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
from supabase import create_client, Client
from postgrest.exceptions import APIError

# ---------- database ----------
@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

@st.cache_data(ttl=60)
def fetch(table: str) -> list:
    return sb.table(table).select("*").execute().data

# ---------- page ----------
st.header("💼 Shiv Enterprise Business Management", text_alignment="center")
st.text(
    "This application helps you manage your business by providing services to "
    "manage items, parties, purchases, sales, expenses, etc. "
    "It also gives you an overview of your business."
)
st.divider()
st.subheader("📊 Profit and Loss")

try:
    sales_list = fetch("sales")
    purchase_list = fetch("purchases")   # <- use the exact table name from Supabase
except APIError as e:
    st.error("Could not load data. The database may be paused, starting up, or the table name is wrong.")
    st.caption(f"Error code: {e.code}")
    st.stop()

# ---------- receivable / payable ----------
total_receive = 0
total_pay = 0

for s in sales_list:
    due = s["amount"] - s["amt_received_paid"]
    if s["return"]:
        total_pay += due
    else:
        total_receive += due

for p in purchase_list:
    due = p["amount"] - p["amt_received_paid"]
    if p["return"]:
        total_receive += due
    else:
        total_pay += due

col1, col2 = st.columns(2)
col1.metric(
    "Receivable", f"₹ {total_receive:,.0f}",
    delta="Remains to Receive", delta_color="green", delta_arrow="down",
    help="Amount not received; customers/parties owe this to you",
)
col2.metric(
    "Payable", f"₹ {total_pay:,.0f}",
    delta="Remains to Pay", delta_color="red", delta_arrow="up",
    help="Amount not paid; you owe this to suppliers/parties",
)

# ---------- chart ----------
def daily_totals(rows: list) -> pd.Series:
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.Series(dtype=float)
    df["created_at"] = pd.to_datetime(df["created_at"])
    is_return = df["return"].fillna(False).astype(bool)
    df["signed"] = df["amount"].where(~is_return, -df["amount"])
    return df.groupby("created_at")["signed"].sum()

trend = pd.concat(
    [daily_totals(sales_list).rename("Sales"),
     daily_totals(purchase_list).rename("Purchases")],
    axis=1,
).fillna(0).sort_index()

if trend.empty:
    st.info("No data yet to chart.")
else:
    trend["Profit"] = trend["Sales"] - trend["Purchases"]
    plot_df = trend[["Sales", "Purchases", "Profit"]].copy()
    plot_df.index = plot_df.index.strftime("%d %b")

    fig, ax = plt.subplots()
    plot_df.plot(kind="bar", ax=ax)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Date")
    ax.set_ylabel("Amount (₹)")
    ax.set_title("Sales vs Purchases by Date")
    plt.xticks(rotation=45)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)
