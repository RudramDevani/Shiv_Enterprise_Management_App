import streamlit as st
import pandas as pd
from supabase import Client, create_client

#database config

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

# app setup

col1, col2 = st.columns(2)

with col1:
    with st.button("Add Party"):
        @st.dialog('Add Party')
        def additems():
            partyname = st.text_input("Enter Party Name*")

            datatab1, datatab2 = st.tabs(['Party Info', 'GST Info'])

            with datatab1:
                phoneno = st.number_input("Enter Contact Number")
                email = st.text_input("Enter the E-Mail ID")
                add = st.text_area("Enter the address")
                state = st.text_input("Enter the state")

            with datatab2:
                gstno = st.text_input("Enter the GST Number")
                gsttype = st.selectbox("GST Type", ['Unregistered/Consumer', 'Registered Business - Regulared', 'Registered Business - Composition'], index=0)

            if st.button("Add Party"):
                st.rerun()
            


            with datatab2:
                gstno = st.text_input("Enter the GST Number")
                gsttype = st.selectbox("GST Type", ['Unregistered/Consumer', 'Registered Business - Regulared', 'Registered Business - Composition'], index=0)
