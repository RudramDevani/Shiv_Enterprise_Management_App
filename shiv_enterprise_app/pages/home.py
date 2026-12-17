import streamlit as st
import pandas as pd
from supabase import create_client, Client
import matplotlib.pyplot as plt
import numpy as np
import datetime as dt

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
purchase_list = sb.table('purchase').select('*').execute().data

total_receive = 0
total_pay = 0

for sales in sales_list:
    if sales["return"] == False:
        total_receive += (sales["amount"] - sales["amt_received_paid"])
    elif sales["return"] == True:
        total_pay += (sales["amount"] - sales["amt_received_paid"])

for purchases in purchase_list:
    if purchases["return"] == True:
        total_receive += (purchases["amount"] - purchases["amt_received_paid"])
    elif purchases["return"] == False:
        total_pay += (purchases["amount"] - purchases["amt_received_paid"])


col1.metric("Receivable", total_receive, delta="Remains to Receive", delta_color='green', delta_arrow="down", help="Amount not received, customers/parties owe the amount to you")
col2.metric("Payable", total_pay, delta="Remains to Pay", delta_color='red', delta_arrow='up', help="Amount not payed, you owe the amount to customers/parties ")

# ---------- graph ----------
datecol1, datecol2 = st.columns(2)
with datecol1:
    stdate = st.date_input("Starting Date")

with datecol2:
    eddate = st.date_input("Ending Date")

if stdate > eddate:
    st.error("Starting date must be on or before the ending date.")
    st.stop()

# one entry per day in range, plus one padding day on each side
step = dt.timedelta(days=1)
sales_by_day = {}
returns_by_day = {}
day = stdate - step
while day <= eddate + step:
    sales_by_day[day] = 0
    returns_by_day[day] = 0
    day += step

for sale in sales_list:
    sale_date = dt.date.fromisoformat(sale['created_at'][:10])   # string -> date
    if stdate <= sale_date <= eddate:
        if sale['return'] == False:
            sales_by_day[sale_date] += sale['amount']      # normal sale
        else:
            returns_by_day[sale_date] += sale['amount']    # returned sale, you pay this back

xvalues = list(sales_by_day.keys())
sales_y = list(sales_by_day.values())
returns_y = list(returns_by_day.values())
net_y = [s - r for s, r in zip(sales_y, returns_y)]

fig, ax = plt.subplots()
ax.plot(xvalues, sales_y, marker="o", color="green", label="Sales")
ax.plot(xvalues, returns_y, marker="o", color="red", label="Returns")
ax.plot(xvalues, net_y, marker="o", color="blue", linestyle="--", label="Net (Sales - Returns)")
ax.set_xlabel("Date")
ax.set_ylabel("Amount (₹)")
ax.legend()
fig.autofmt_xdate()
st.pyplot(fig)
plt.close(fig)
