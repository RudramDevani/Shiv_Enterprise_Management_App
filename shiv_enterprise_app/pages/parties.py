import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError

#database config

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

PARTY_TABLE = "parties"   # change to the exact table name in Supabase

# dialog (defined at the top level)

party_list = sb.table(PARTY_TABLE).select('*').execute().data

partynames = []
for parties in party_list:
    partynames.append(parties['party_name'])

@st.dialog("Add Party")
def add_party():
    partyname = st.text_input("Enter Party Name*")

    datatab1, datatab2 = st.tabs(["Party Info", "GST Info"])

    with datatab1:
        selling_purchasing_info = st.selectbox("You are: ", ['Selling', 'Purchasing'])
        phoneno = st.text_input("Enter Contact Number")
        email = st.text_input("Enter the E-Mail ID")
        add = st.text_area("Enter the address")
        state = st.text_input("Enter the state")

    with datatab2:
        gstno = st.text_input("Enter the GST Number")
        gsttype = st.selectbox(
            "GST Type",
            ["Unregistered/Consumer", "Registered Business - Regular", "Registered Business - Composition"],
            index=0,
        )

    if st.button("Save Party", key="save_party"):
        if not partyname.strip():
            st.error("Party name is required.")
            return
        try:
            sb.table(PARTY_TABLE).insert({
                "selling_purchasing": selling_purchasing_info,
                "party_name": partyname.strip(),
                "phone_number": phoneno.strip(),
                "email": email.strip(),
                "address": add.strip(),
                "state": state.strip(),
                "gst_number": gstno.strip(),
                "gst_type": gsttype,
            }).execute()
        except APIError as e:
            st.error(f"Could not save the party (error code {e.code}). Check the table and column names.")
            return
        st.rerun()   # closes the dialog and refreshes the page


@st.dialog("Delete Party")
def del_party():
    pname = st.selectbox("Enter Party Name*", partynames)

    if st.button("Delete Party"):
        sb.table(PARTY_TABLE).delete().eq('party_name', pname).execute()
        st.rerun()

# app setup

col1, col2 = st.columns(2)

with col1:
    if st.button("Add Party", key="open_add_party"):
        add_party()

with col2:
    if st.button("Remove Party"):
        del_party()

partydata = sb.table(PARTY_TABLE).select("selling_purchasing, party_name, phone_number, email, gst_number, gst_type, address, state, balance, pay_receive").execute().data

if partydata:
    st.dataframe(pd.DataFrame(partydata), hide_index=True)
else:
    st.info('No Parties Listed')    
