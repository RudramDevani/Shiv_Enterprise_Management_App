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

rows = sb.table('sales').select('*').execute()
f = open("rows.txt", "w")
f.write(rows)
f.close()
