import streamlit as st

with st.sidebar:
    st.navigation([
        st.Page('pages/home.py', title='Home'),
        st.Page('pages/items.py', title='Items'),
        st.Page('pages/purchases.py', title='Purchases'),
        st.Page('pages/sales.py', title='Sales'),
        st.Page('pages/reports.py', title='Reports')
    ])
