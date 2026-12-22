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
PURCHASE_TABLE = 'purchase'
PAYMENT_OUT_TABLE = 'payment_out'
EXPENSE = 'expences'

#app setup

itemdata = sb.table(ITEM_TABLE).select('*').execute().data

itemnamelist = []
itemunitlist = []
itempricelist = []
itemtaxlist = []

for items in itemdata:
    itemnamelist.append(items['item_name'])
    itemunitlist.append(items['unit'])
    itempricelist.append(items['purchase_price'])
    itemtaxlist.append(items['Taxes'])

partydata = sb.table(PARTY_TABLE).select('*').execute().data

partynamelist = []
partycontactlist = []
partybalance = []

for parties in partydata:
    partynamelist.append(parties['party_name'])
    partycontactlist.append(parties['phone_number'])
    partybalance.append(parties['balance'])

purchase_tab, return_tab, payment_in, expences_tab = st.tabs(['Purchases', 'Purchase Returns', 'Payment Out', 'Expences'])

with purchase_tab:
    @st.dialog('Add Purchases')
    def add_purchase():
        st.text('Party Details')
 
        party_name = st.selectbox('Party Name', partynamelist)
        partyindex = partynamelist.index(party_name)
        contact = partycontactlist[partyindex]
        st.write(contact)
        balance = partybalance[partyindex]

        st.divider()
        
        st.text('Item Purchased Details')

        bill_number = st.text_input('Bill Number')   
        item = st.selectbox('Item', itemnamelist)

        itemindex = itemnamelist.index(item)

        qty = st.number_input('Quantity')
        unit = itemunitlist[itemindex]
        st.write('Unit: ', unit)
        price_per_unit = itempricelist[itemindex]
        st.write('Price per Unit', price_per_unit)
        discount = st.number_input('Discount')
        tax = itemtaxlist[itemindex]
        st.write('Tax', tax)
        amount = 0

        if tax == 0:
            amount = qty*price_per_unit
        elif tax in ['IGST@0.25%', 'GST@0.25%']:
            amount = qty*(price_per_unit + price_per_unit*0.0025)
        elif tax in ['IGST@3%', 'GST@3%']:
            amount = qty*(price_per_unit + price_per_unit*0.03)
        elif tax in ['IGST@5%', 'GST@5%']:
            amount = qty*(price_per_unit + price_per_unit*0.05)
        elif tax in ['IGST@12%', 'GST@12%']:
            amount = qty*(price_per_unit + price_per_unit*0.12)
        elif tax in ['IGST@18%', 'GST@18%']:
            amount = qty*(price_per_unit + price_per_unit*0.18)
        elif tax in ['IGST@28%', 'GST@28%']:
            amount = qty*(price_per_unit + price_per_unit*0.28)
        elif tax in ['IGST@40%', 'GST@40%']:
            amount = qty*(price_per_unit + price_per_unit*0.40)
        st.write('Amount', amount)

        amt = st.number_input('Amount Paid')
        balance += amount - amt

        if st.button('Add Data'):
            sb.table(PURCHASE_TABLE).insert({
                'bill_number': bill_number,
                'party_name': party_name,
                'contact': contact,
                'item': item,
                'qty': qty,
                'unit': unit,
                'price_per_unit': price_per_unit,
                'discount': discount,
                'tax': tax,
                'amount': amount,
                'amt_paid_received': amt
            }).execute()
            if balance > 0:
                sb.table(PARTY_TABLE).update({'balance': balance, 'pay_receive': 'pay'}).eq('party_name', party_name).execute()
            elif balance < 0:
                sb.table(PARTY_TABLE).update({'balance': balance, 'pay_receive': 'receive'}).execute()
            st.rerun()

@st.dialog('Delete Purchases')
def del_purchases():
    purcahse_id = 0

col1, col2 = st.columns(2)

with col1:
    if st.button("Add Purchases"):
        add_purchase()
