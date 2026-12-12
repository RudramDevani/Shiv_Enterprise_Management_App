import streamlit as st

st.header("Shiv Enterprise")

with st.sidebar:
    st.navigation([
        st.Page('home.py', title='Home'),
        st.Page('items.py', title='Items')
    ])