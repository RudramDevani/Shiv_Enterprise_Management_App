import streamlit as st
import pandas as pd
from supabase import create_client, Client
import matplotlib.pyplot as plt
import numpy as np

#database config

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

#app confiq

st.header("💼 Shiv Enterprise Business Management", text_alignment="center")
st.text("This application helps you to manage your business by providing you the services to manage items, parties, purchases, sales, expences, etc. This app aso gives you the overview or your business")
st.divider()
st.subheader("📊 Profit and Loss")

col1, col2 = st.columns(2)

sales_list = sb.table('sales').select('amount, amt_received_paid, return').execute().data
total_sale = 0
total_received = 0
for sale_data in sales_list:
    if sale_data["return"] == False:
        total_sale += sale_data["amount"]
        total_received += sale_data["amt_received_paid"]
    elif sale_data["return"] == True:
        total_sale -= sale_data["amount"]
        total_received -= sale_data["amt_received_paid"]

col1.metric("Profit", total_sale, delta=f"received {total_received}", delta_color="green", delta_arrow="up")
