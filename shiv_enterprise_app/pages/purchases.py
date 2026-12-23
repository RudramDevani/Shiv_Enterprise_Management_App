import re
import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError
import subprocess, sys, tempfile, os
from modules.bill import generatebill

@st.cache_resource(show_spinner="Setting up PDF engine (first run only)...")
def install_chromium():
    subprocess.run(
        [sys.executable, "-m", "playwright", "install", "chromium"],
        check=True,
    )

install_chromium()

@st.cache_data(show_spinner="Creating PDF...")
def html_to_pdf(html: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        html_path = os.path.join(tmp, "invoice.html")
        pdf_path = os.path.join(tmp, "invoice.pdf")

        with open(html_path, "w", encoding="utf-8") as f:
            f.write(html)

        script = f'''
from playwright.sync_api import sync_playwright
import pathlib
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(pathlib.Path(r"{html_path}").as_uri(), wait_until="networkidle")
    page.pdf(path=r"{pdf_path}", format="A4", print_background=True,
             margin={{"top": "0", "right": "0", "bottom": "0", "left": "0"}})
    browser.close()
'''
        result = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr[-1500:])

        with open(pdf_path, "rb") as f:
            return f.read()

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

PAID_COL = 'amt_paid_received'   # paid (normal) / received back (return) column

# ---------- helpers ----------
# Balance convention: balance > 0 -> we need to pay, balance < 0 -> they need to pay us

def tax_rate(tax) -> float:
    """'GST@18%' -> 0.18, 'IGST@0.25%' -> 0.0025, 0 / None -> 0"""
    m = re.search(r'@\s*([\d.]+)\s*%', str(tax))
    return float(m.group(1)) / 100 if m else 0.0

def calc_amount(qty, price, discount, tax) -> float:
    """Tax is applied after discount."""
    return round((qty * price - discount) * (1 + tax_rate(tax)), 2)

def balance_effect(amount, settled, is_return) -> float:
    """How one bill changes the party balance. The ONLY place the sign rule lives.
    normal purchase: +(amount - paid)      -> we owe more
    purchase return: -(amount - received)  -> we owe less (or they owe us)"""
    due = amount - settled
    return -due if is_return else due

def pay_receive_label(balance: float):
    balance = round(balance, 2)
    if balance > 0:
        return 'pay'
    if balance < 0:
        return 'receive'
    return None

def describe_balance(balance: float) -> str:
    balance = round(balance, 2)
    if balance > 0:
        return f"You need to pay ₹{balance:,.2f}"
    if balance < 0:
        return f"They need to pay you ₹{abs(balance):,.2f}"
    return "Settled (₹0)"

def get_party_balance(party_name: str):
    """Fresh balance straight from the database (None if the party doesn't exist)."""
    rows = sb.table(PARTY_TABLE).select('balance').eq('party_name', party_name).execute().data
    if not rows:
        return None
    return rows[0]['balance'] or 0

def save_party_balance(party_name: str, new_balance: float):
    new_balance = round(new_balance, 2)
    sb.table(PARTY_TABLE).update({
        'balance': new_balance,
        'pay_receive': pay_receive_label(new_balance),
    }).eq('party_name', party_name).execute()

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

# ---------- one dialog for both purchase and return ----------

def bill_dialog_body(is_return: bool):
    if not partynamelist or not itemnamelist:
        st.warning('Add at least one party and one item first.')
        return

    prefix = 'ret' if is_return else 'pur'   # keeps widget keys separate

    st.text('Party Details')
    party_name = st.selectbox('Party Name', partynamelist, key=f'{prefix}_party')
    contact = partycontactlist[partynamelist.index(party_name)]
    st.write(contact)

    st.divider()
    st.text('Item Returned Details' if is_return else 'Item Purchased Details')

    bill_number = st.text_input('Bill Number', key=f'{prefix}_bill')
    item = st.selectbox('Item', itemnamelist, key=f'{prefix}_item')
    itemindex = itemnamelist.index(item)

    qty = st.number_input('Quantity', min_value=0.0, key=f'{prefix}_qty')
    unit = itemunitlist[itemindex]
    st.write('Unit: ', unit)
    price_per_unit = itempricelist[itemindex]
    st.write('Price per Unit', price_per_unit)
    discount = st.number_input('Discount', min_value=0.0, key=f'{prefix}_disc')
    tax = itemtaxlist[itemindex]
    st.write('Tax', tax)

    amount = calc_amount(qty, price_per_unit, discount, tax)
    st.write('Amount', amount)

    amt = st.number_input(
        'Amount Received Back' if is_return else 'Amount Paid',
        min_value=0.0, key=f'{prefix}_amt',
    )

    # live preview of the new balance
    old_balance = get_party_balance(party_name)
    if old_balance is not None:
        new_balance = old_balance + balance_effect(amount, amt, is_return)
        st.info(f"Current: {describe_balance(old_balance)}\n\nAfter saving: {describe_balance(new_balance)}")

    if st.button('Add Return' if is_return else 'Add Data', key=f'{prefix}_save'):
        if qty <= 0:
            st.error('Quantity must be more than 0.')
            return
        if old_balance is None:
            st.error('Party not found.')
            return
        try:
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
                'return': is_return,
            }).execute()
            save_party_balance(party_name, old_balance + balance_effect(amount, amt, is_return))
        except APIError as e:
            st.error(f'Could not save (error code {e.code}). Check the column names.')
            return
        st.rerun()

@st.dialog('Add Purchases')
def add_purchase():
    bill_dialog_body(is_return=False)

@st.dialog('Add Purchase Return')
def add_return():
    bill_dialog_body(is_return=True)

# ---------- delete ----------

@st.dialog('Delete Purchases')
def del_purchases():
    rows = (
        sb.table(PURCHASE_TABLE).select('*')
        .order('id', desc=True).limit(50)
        .execute().data
    )
    if not rows:
        st.info('Nothing to delete.')
        return

    labels = {
        r['id']: f"#{r['id']} | {str(r['created_at'])[:10]} | "
                 f"{'RETURN' if r.get('return') else 'Purchase'} | Bill {r['bill_number']} | "
                 f"{r['party_name']} | {r['item']} | ₹{r['amount']}"
        for r in rows
    }
    chosen_id = st.selectbox(
        'Select the entry to delete (latest 50)',
        list(labels.keys()),
        format_func=lambda i: labels[i],
    )
    row = next(r for r in rows if r['id'] == chosen_id)

    settled = row.get(PAID_COL) or 0
    effect = balance_effect(row['amount'], settled, bool(row.get('return')))
    st.write(f"Party: **{row['party_name']}**")
    st.write(f"Amount: ₹{row['amount']}  |  {'Received back' if row.get('return') else 'Paid'}: ₹{settled}")
    st.caption(f"Deleting this changes the party balance by ₹{-effect:,.2f}.")

    confirm = st.checkbox('Yes, delete this entry permanently')

    if st.button('Delete', disabled=not confirm):
        try:
            current = get_party_balance(row['party_name'])
            sb.table(PURCHASE_TABLE).delete().eq('id', row['id']).execute()
            if current is not None:
                save_party_balance(row['party_name'], current - effect)
            else:
                st.warning('Entry deleted, but the party was not found, so no balance was changed.')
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

    recent_purchase = sb.table(PURCHASE_TABLE).select('*').eq('return', False).execute().data
    billnolist = ['all']

    for bills in recent_purchase:
        if bills['bill_number'] not in billnolist:
            billnolist.append(bills['bill_number'])

    select_by_billno = st.selectbox('Search by Bill Number', billnolist)
    if select_by_billno == 'all':
        purchase_data = sb.table(PURCHASE_TABLE).select('id', 'bill_number', 'party_name', 'contact', 'item', 'unit', 'qty', 'price_per_unit', 'discount', 'tax', 'amount', 'amt_paid_received', 'created_at', 'return').eq('return', False).execute().data
        st.dataframe(pd.DataFrame(purchase_data), hide_index=True)
    else:
        purchase_data = sb.table(PURCHASE_TABLE).select('id', 'bill_number', 'party_name', 'contact', 'item', 'unit', 'qty', 'price_per_unit', 'discount', 'tax', 'amount', 'amt_paid_received', 'created_at', 'return').match({'bill_number': select_by_billno, 'return': False}).execute().data
        st.dataframe(pd.DataFrame(purchase_data), hide_index=True)

    party__label = 'Seller'
    party__name = purchase_data[0]['party_name']
    party__address = ''
    party__gstin = ''
    party__contact = 0
    date = purchase_data[0]['created_at']

    parties_data = sb.table(PARTY_TABLE).select('*').execute().data
    for sellerdetail in parties_data:
        if sellerdetail['party_name'] == party__name:
            party__address = sellerdetail['address']
            party__gstin = sellerdetail['gst_number']
            party__contact = sellerdetail['phone_number']

            break

    seller__name = 'JAY ARVINDBHAI DOBARIYA'
    seller__address = 'Building No./Flat No .: 36 Saurashtra Darshan Kathodara, Behind Sukan Veli Appartment, Kamrej, Surat, Gujarat 394326'
    
    goods_list = []
    quantity_list = []
    rate_list = []
    unit_list = []
    discount_list = []
    amount_list = []
    for goods in purchase_data:
        goods_list.append(goods['item'])
        quantity_list.append(goods['qty'])
        rate_list.append(goods['price_per_unit'])
        unit_list.append(goods['unit'])
        discount_list.append(goods['discount'])
        amount_list.append(goods['amount'])

    html_string = generatebill(select_by_billno, 'Purchase Invoice', seller__name, seller__address, party__label, party__name, party__address, party__gstin, party__contact, date, goods_list, quantity_list, rate_list, unit_list, discount_list, amount_list)
    st.download_button(
    label="⬇️ Download Bill PDF",
    data=html_to_pdf(html_string),
    file_name="bill.pdf",
    mime="application/pdf",)

with return_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Purchase Return'):
            add_return()
    with col2:
        if st.button('Delete Return'):
            del_purchases()

    st.subheader('Recent Returns')
    
    recent_return = sb.table(PURCHASE_TABLE).select('*').eq('return', True).execute().data
    billnumlist = ['all']

    for bills in recent_return:
        if bills['bill_number'] not in billnumlist:
            billnumlist.append(bills['bill_number'])

    search_by_billno = st.selectbox('Search data by Bill Number', billnumlist)
    if search_by_billno == 'all':
        purchase_data = sb.table(PURCHASE_TABLE).select('id', 'bill_number', 'party_name', 'contact', 'item', 'unit', 'qty', 'price_per_unit', 'discount', 'tax', 'amount', 'amt_paid_received', 'created_at', 'return').eq('return', True).execute().data
        st.dataframe(pd.DataFrame(purchase_data), hide_index=True)
    else:
        purchase_data = sb.table(PURCHASE_TABLE).select('id', 'bill_number', 'party_name', 'contact', 'item', 'unit', 'qty', 'price_per_unit', 'discount', 'tax', 'amount', 'amt_paid_received', 'created_at', 'return').match({'bill_number': search_by_billno, 'return': True}).execute().data
        st.dataframe(pd.DataFrame(purchase_data), hide_index=True)

with payment_tab:
    st.info('Payment out coming soon.')

with expences_tab:
    st.info('Expences coming soon.')
