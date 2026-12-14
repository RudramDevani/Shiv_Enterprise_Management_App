import streamlit as st
import pandas as pd
from supabase import create_client, Client
from postgrest.exceptions import APIError

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

st.header("💼 Shiv Enterprise Business Management", text_alignment="center")
st.text("This application helps you manage your business by providing services to manage items, parties, purchases, sales, expenses, etc. It also gives you an overview of your business.")
st.divider()
st.subheader("📊 Profit and Loss")

try:
    rows = sb.table("sales").select("*").execute()
    st.dataframe(pd.DataFrame(rows.data))
except APIError as e:
    st.error("Supabase error")
    st.json(e.json() if hasattr(e, "json") else str(e))
    st.stop()
