import streamlit as st
import pandas as pd
from supabase import create_client, Client
import matplotlib.pyplot as plt
import numpy as np
import datetime as dt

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

datecol1, datecol2 = st.columns(2)
with datecol1:
    stdate = st.date_input("Starting Date")

with datecol2:
    eddate = st.date_input("Ending Date")


step = dt.timedelta(days=1)
inidate1 = stdate - step
inidate2 = inidate1 - step

fndate1 = eddate + step
fndate2 = fndate1 + step

datedict = {inidate2: 0, inidate1: 0}
for datelist1 in sales_list:
    if datelist1['return'] == False:
        if datelist1['created_at'] >= stdate and datelist1['created_at'] <= eddate:
            datedict[datelist1['created_at']] = datelist1['amount']

xvalues = list(datedict.keys())
yvalues = list(datedict.values())

ax.plot(xvalues, yvalues)
st.pyplot(fig)
