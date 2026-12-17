import streamlit as st
import pandas as pd
from supabase import create_client, Client
import matplotlib.pyplot as plt
import numpy as np

#graph config
fig, ax = plt.subplots()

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

try:
    sales_list = sb.table('sales').select('*').execute()
    purchase_list = sb.table('purchase').select('*').execute()

except Exception as e:
    st.error(f"Supabase Database Error: {e}")
    st.stop()

total_receive = 0
total_pay = 0

for sales in sales_list.data:
    if sales["return"] == False:
        total_receive += (sales["amount"] - sales["amt_received_paid"])
    elif sales["return"] == True:
        total_pay += (sales["amount"] - sales["amt_received_paid"])

for purchases in purchase_list.data:
    if purchases["return"] == True:
        total_receive += (purchases["amount"] - purchases["amt_received_paid"])
    elif purchases["return"] == False:
        total_pay += (purchases["amount"] - purchases["amt_received_paid"])    


col1.metric("Receivable", total_receive, delta="Remains to Receive", delta_color='green', delta_arrow="down", help="Amount not received, customers/parties owe the amount to you")
col2.metric("Payable", total_pay, delta="Remains to Pay", delta_color='red', delta_arrow='up', help="Amount not payed, you owe the amount to customers/parties ")

xvalues = []
yvalues = []

for ysale in sales_list.data:
    yvalues.append(ysale["amount"])
    xvalues.append(ysale["created_at"])

for ypurchase in purchase_list.data:
    yvalues.append(0 - ypurchase["amount"])
    xvalues.append(ypurchase['created_at'])

ax.plot(xvalues, yvalues)
st.pyplot(fig)
