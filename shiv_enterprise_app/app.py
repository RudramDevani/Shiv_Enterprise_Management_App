import streamlit as st

st.header("Shiv Enterprise")


st.navigation([
    st.Page('home.py', title='Home', icon=""),
    st.Page('items.py', title='Items', icon="")
])
