import re
import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError

# ---------- database setup ----------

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

PAID_COL = 'amt_paid_received'   # paid-amount column in the purchase table

# ---------- helpers ----------

def tax_rate(tax) -> float:
    """'GST@18%' -> 0.18, 'IGST@0.25%' -> 0.0025, 0 / None -> 0"""
    m = re.search(r'@\s*([\d.]+)\s*%', str(tax))
    return float(m.group(1)) / 100 if m else 0.0

def pay_receive_label(balance: float):
    if balance > 0:
        return 'pay'
    if balance < 0:
        return 'receive'
    return None

def get_party_balance(party_name: str):
    """Fresh balance straight from the database (None if the party doesn't exist)."""
    rows = sb.table(PARTY_TABLE).select('balance').eq('party_name', party_name).execute().data
    if not rows:
        return None
    return rows[0]['balance'] or 0

# ---------- load data ----------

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

for parties in partydata:
    partynamelist.append(parties['party_name'])
    partycontactlist.append(parties['phone_number'])

# ---------- dialogs ----------

@st.dialog('Add Purchases')
def add_purchase():
    if not partynamelist or not itemnamelist:
        st.warning('Add at least one party and one item first.')
        return

    st.text('Party Details')
    party_name = st.selectbox('Party Name', partynamelist)
    contact = partycontactlist[partynamelist.index(party_name)]
    st.write(contact)

    st.divider()
    st.text('Item Purchased Details')

    bill_number = st.text_input('Bill Number')
    item = st.selectbox('Item', itemnamelist)
    itemindex = itemnamelist.index(item)

    qty = st.number_input('Quantity', min_value=0.0)
    unit = itemunitlist[itemindex]
    st.write('Unit: ', unit)
    price_per_unit = itempricelist[itemindex]
    st.write('Price per Unit', price_per_unit)
    discount = st.number_input('Discount', min_value=0.0)
    tax = itemtaxlist[itemindex]
    st.write('Tax', tax)

    # tax is applied after discount
    amount = round((qty * price_per_unit - discount) * (1 + tax_rate(tax)), 2)
    st.write('Amount', amount)

    amt = st.number_input('Amount Paid', min_value=0.0)

    if st.button('Add Data'):
        if qty <= 0:
            st.error('Quantity must be more than 0.')
            return
        try:
            old_balance = get_party_balance(party_name)
            if old_balance is None:
                st.error('Party not found.')
                return
            new_balance = old_balance + amount - amt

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
                PAID_COL: amt,
                'return': False,
            }).execute()

            sb.table(PARTY_TABLE).update({
                'balance': new_balance,
                'pay_receive': pay_receive_label(new_balance),
            }).eq('party_name', party_name).execute()
        except APIError as e:
            st.error(f'Could not save (error code {e.code}). Check the column names.')
            return
        st.rerun()


@st.dialog('Delete Purchases')
def del_purchases():
    rows = (
        sb.table(PURCHASE_TABLE).select('*')
        .order('id', desc=True).limit(50)
        .execute().data
    )
    if not rows:
        st.info('No purchases to delete.')
        return

    labels = {
        r['id']: f"#{r['id']} | {str(r['created_at'])[:10]} | Bill {r['bill_number']} | "
                 f"{r['party_name']} | {r['item']} | ₹{r['amount']}"
        for r in rows
    }
    chosen_id = st.selectbox(
        'Select the purchase to delete (latest 50)',
        list(labels.keys()),
        format_func=lambda i: labels[i],
    )
    row = next(r for r in rows if r['id'] == chosen_id)

    paid = row.get(PAID_COL) or 0
    due = row['amount'] - paid
    st.write(f"Party: **{row['party_name']}**")
    st.write(f"Amount: ₹{row['amount']}  |  Paid: ₹{paid}  |  Unpaid: ₹{due}")
    st.caption("Deleting this also reverses its effect on the party's balance.")

    confirm = st.checkbox('Yes, delete this purchase permanently')

    if st.button('Delete Purchase', disabled=not confirm):
        # this purchase added (amount - paid) to the balance (a return row did the opposite)
        effect = due * (-1 if row.get('return') else 1)
        try:
            current = get_party_balance(row['party_name'])

            sb.table(PURCHASE_TABLE).delete().eq('id', row['id']).execute()

            if current is not None:
                new_balance = current - effect
                sb.table(PARTY_TABLE).update({
                    'balance': new_balance,
                    'pay_receive': pay_receive_label(new_balance),
                }).eq('party_name', row['party_name']).execute()
            else:
                st.warning('Purchase deleted, but the party was not found, so no balance was changed.')
        except APIError as e:
            st.error(f'Could not delete (error code {e.code}).')
            return
        st.rerun()

# ---------- page ----------

purchase_tab, return_tab, payment_tab, expences_tab = st.tabs(
    ['Purchases', 'Purchase Returns', 'Payment Out', 'Expences']
)

with purchase_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Purchases'):
            add_purchase()
    with col2:
        if st.button('Delete Purchases'):
            del_purchases()

    st.subheader('Recent Purchases')
    recent = (
        sb.table(PURCHASE_TABLE).select('*')
        .order('id', desc=True).limit(10)
        .execute().data
    )
    if recent:
        st.dataframe(pd.DataFrame(recent), hide_index=True)
    else:
        st.info('No purchases yet.')

with return_tab:
    st.info('Purchase returns coming soon.')

with payment_tab:
    st.info('Payment out coming soon.')

with expences_tab:
    st.info('Expences coming soon.')
