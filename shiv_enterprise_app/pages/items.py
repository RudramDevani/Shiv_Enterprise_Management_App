import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError

# database setup

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

PARTY_TABLE = 'parties'
ITEM_TABLE = 'items'

# app setup

@st.dialog('Add Item')
def add_item():
    col1, col2, unitcol = st.columns(3)
    col3, col4 = st.columns(2)

    with col1:
        itemname = st.text_input('Item Name*')

    with col2:
        itemhsn = st.text_input('Item HSN')

    with unitcol:
        unit = st.text_input('Unit')

    with col3:
        category = st.text_input('Category')

    with col4:
        itemcode = st.text_input("Item Code")

    st.divider()

    st.text('Sales')
    saleprice = st.number_input("Sale Price")

    st.text('Purchases')
    purchaseprice = st.number_input("Purchase Price")

    st.text('Taxes')
    taxes = st.selectbox('Tax Rate', [0, 'IGST@0.25%', 'GST@0.25%', 'IGST@3%', 'GST@3%', 'IGST@5%', 'GST@5%', 'IGST@12%', 'GST@12%', 'IGST@18%', 'GST@18%', 'IGST@28%', 'GST@28%', 'IGST@40%', 'GST@40%'])

    if st.button("Add the Item"):
        sb.table(ITEM_TABLE).insert({'item_name': itemname, 'hsn': itemhsn, 'unit': unit, 'category': category, 'item_code': itemcode, 'sale_price': saleprice, 'purchase_price': purchaseprice, 'Taxes': taxes}).execute()
        st.rerun()

@st.dialog("Delete Item")
def del_item():
    itemdata = sb.table(ITEM_TABLE).select('item_name').execute().data
    itemlist = []

    for items in itemdata:
        itemlist.append(items['item_name'])

    remitem = st.selectbox('Item Name', itemlist)

    if st.button('Remove Item'):
        sb.table(ITEM_TABLE).delete().eq('item_name', remitem).execute()
        st.rerun()

appcol1, appcol2 = st.columns(2)

with appcol1:
    if st.button('Add Item'):
        add_item()

with appcol2:
    if st.button("Delete Item"):
        del_item()

itemdata = sb.table(ITEM_TABLE).select('item_code', 'item_name', 'unit', 'category', 'hsn', 'stock', 'sale_price', 'purchase_price', 'Taxes').execute().data

if itemdata:
    st.dataframe(pd.DataFrame(itemdata), hide_index=True)
else:
    st.info('No items data available')
