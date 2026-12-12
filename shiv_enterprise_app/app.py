import streamlit as st

st.header("Shiv Enterprise")


st.navigation([
    st.Page('pages/home.py', title='Home'),
    st.Page('pages/items.py', title='Items')
])
