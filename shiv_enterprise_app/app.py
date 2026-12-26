import streamlit as st
from supabase import create_client

# Page config
st.set_page_config(page_title="Shiv Enterprise", page_icon="💼",
                   layout="wide", initial_sidebar_state="expanded")

# One Supabase client per browser session (never share it between users)
if "supabase" not in st.session_state:
    st.session_state.supabase = create_client(
        st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"]
    )
supabase = st.session_state.supabase


def login_page():
    _, middle, _ = st.columns([1, 1.2, 1])
    with middle:
        st.title("💼 Shiv Enterprise")
        st.caption("Log in to manage your business")

        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in", use_container_width=True)

        if submitted:
            if not email or not password:
                st.warning("Enter your email and password.")
                return
            try:
                supabase.auth.sign_in_with_password(
                    {"email": email.strip(), "password": password}
                )
            except Exception as e:
                st.error(f"Login failed: {e}")
            else:
                st.rerun()


# Not logged in: register only the login page, so other pages can't be opened
if supabase.auth.get_session() is None:
    st.navigation([st.Page(login_page, title="Log in")], position="hidden").run()
    st.stop()

# Logged in
pg = st.navigation([
    st.Page("pages/home.py", title="Home"),
    st.Page("pages/parties.py", title="Parties"),
    st.Page("pages/items.py", title="Items"),
    st.Page("pages/purchases.py", title="Purchases and Expenses"),
    st.Page("pages/sales.py", title="Sales"),
    st.Page("pages/reports.py", title="Reports"),
])

with st.sidebar:
    st.caption(f"Logged in as {supabase.auth.get_session().user.email}")
    if st.button("Log out", use_container_width=True):
        supabase.auth.sign_out()
        st.session_state.clear()
        st.rerun()

pg.run()
