import streamlit as st
#page config

st.set_page_config(page_title="Shiv Enterprise", page_icon="💼", layout='wide', initial_sidebar_state='expanded')

pg = st.navigation([
    st.Page('pages/home.py', title='Home'),
    st.Page('pages/parties.py', title='Parties'),
    st.Page('pages/items.py', title='Items'),
    st.Page('pages/purchases.py', title='Purchases and Expence'),
    st.Page('pages/sales.py', title='Sales'),
    st.Page('pages/reports.py', title='Reports')
])
pg.run()
