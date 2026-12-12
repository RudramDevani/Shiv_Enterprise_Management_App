import streamlit as st

st.header("Shiv Enterprise")

with st.sidebar:
    st.navigation([st.Page('pages/home.py', title='Home')])
    st.text("Hello world")
    st.navigation([st.Page('pages/items.py', title="Items")])
