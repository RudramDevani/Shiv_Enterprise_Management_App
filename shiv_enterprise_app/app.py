import streamlit as st

st.header("Shiv Enterprise")

with st.sidebar:
    st.text("Hello")
    st.navigation([
        st.Page('pages/home.py', title='Home'),
        st.Page('pages/items.py', title='Items')
    ])
