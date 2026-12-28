import re
import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError
from weasyprint import HTML
from modules.bill import generatebill

# ---------- your business details ----------

SELLER_NAME = 'Shiv Enterprise'
SELLER_ADDRESS = 'Kathodara, Surat, Gujarat'
SELLER_CONTACT = '+91 99984 01336 (JAY PATEL)\n +91 97266 25853(RONAK PATEL)'
SELLER_MAIL = 'shiventerprise@gmail.com'

# ---------- PDF engine (WeasyPrint) ----------

@st.cache_data(show_spinner="Creating PDF...")
def html_to_pdf(html: str) -> bytes:
    return HTML(string=html).write_pdf()

# ---------- database setup ----------

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

PARTY_TABLE = 'parties'
ITEM_TABLE = 'items'
SALES_TABLE = 'sales'
PAYMENT_IN_TABLE = 'payment_in'

PAID_COL = 'amt_received_paid'   # received (normal sale) / refunded (return) column

SALES_COLUMNS = ['id', 'bill_number', 'party_name', 'contact', 'item', 'unit', 'qty',
                 'price_per_unit', 'discount', 'tax', 'amount', PAID_COL, 'created_at', 'return']

NO_BILL = '— No specific bill —'

# ---------- helpers ----------
# Balance convention: balance > 0 -> we need to pay, balance < 0 -> they need to pay us

def tax_rate(tax) -> float:
    """'GST@18%' -> 0.18, 'IGST@0.25%' -> 0.0025, 0 / None -> 0"""
    m = re.search(r'@\s*([\d.]+)\s*%', str(tax))
    return float(m.group(1)) / 100 if m else 0.0

def balance_effect(amount, settled, is_return) -> float:
    """How one bill changes the party balance. The ONLY place the sign rule lives.
    sale:         -(amount - received)  -> the customer owes us more (balance goes down)
    sales return: +(amount - refunded)  -> we owe the customer (balance goes up)"""
    due = amount - settled
    return due if is_return else -due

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
itemstocklist = []

for items in itemdata:
    itemnamelist.append(items['item_name'])
    itemunitlist.append(items['unit'])
    itempricelist.append(items['sale_price'])
    itemtaxlist.append(items['Taxes'])
    itemstocklist.append(items['stock'])

partydata = sb.table(PARTY_TABLE).select('*').execute().data

partynamelist = []
partycontactlist = []

for parties in partydata:
    partynamelist.append(parties['party_name'])
    partycontactlist.append(parties['phone_number'])

# ---------- one dialog for both sale and sales return ----------

def bill_dialog_body(is_return: bool):
    if not partynamelist or not itemnamelist:
        st.warning('Add at least one party and one item first.')
        return

    prefix = 'sret' if is_return else 'sal'   # keeps widget keys separate

    st.text('Party Details')
    party_name = st.selectbox('Party Name', partynamelist, key=f'{prefix}_party')
    contact = partycontactlist[partynamelist.index(party_name)]
    st.write(contact)

    st.divider()
    st.text('Item Returned Details' if is_return else 'Item Sold Details')

    bill_number = st.text_input('Bill Number', key=f'{prefix}_bill')
    item = st.selectbox('Item', itemnamelist, key=f'{prefix}_item')
    itemindex = itemnamelist.index(item)

    qty = st.number_input('Quantity', min_value=0.0, key=f'{prefix}_qty')
    unit = itemunitlist[itemindex]
    st.write('Unit: ', unit)
    price_per_unit = itempricelist[itemindex]
    st.write('Price per Unit', price_per_unit)
    discount = st.number_input('Discount', min_value=0.0, key=f'{prefix}_disc')

    # tax comes from the item, no need to ask again
    tax = st.selectbox('Tax', [0, 'IGST@0.25%', 'GST@0.25%', 'IGST@3%', 'GST@3%', 'IGST@5%', 'GST@5%', 'IGST@12%', 'GST@12%', 'IGST@18%', 'GST@18%', 'IGST@28%', 'GST@28%', 'IGST@40%', 'GST@40%'])
    st.write('Tax', tax)

    taxable = qty * price_per_unit - discount          # amt
    tax_amount = round(taxable * tax_rate(tax), 2)     # amt * 18 / 100
    amount = round(taxable + tax_amount, 2)            # amt + amt * 18 / 100

    st.write('Amount before tax', round(taxable, 2))
    st.write('Tax amount', tax_amount)
    st.write('Total Amount', amount)

    amt = st.number_input(
        'Amount Refunded' if is_return else 'Amount Received',
        min_value=0.0, key=f'{prefix}_amt',
    )

    old_stock = itemstocklist[itemindex]
    if is_return == False:
        new_stock = old_stock - qty
    else:
        new_stock = old_stock + qty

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
            sb.table(SALES_TABLE).insert({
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
            sb.table(ITEM_TABLE).update({'stock': new_stock}).eq('item_name', item).execute()
        except APIError as e:
            st.error(f'Could not save (error code {e.code}). Check the column names.')
            return
        st.rerun()

@st.dialog('Add Sale')
def add_sale():
    bill_dialog_body(is_return=False)

@st.dialog('Add Sales Return')
def add_sales_return():
    bill_dialog_body(is_return=True)

# ---------- delete sale / sales return ----------

@st.dialog('Delete Entry')
def del_sales(is_return: bool):
    prefix = 'sret' if is_return else 'sal'

    rows = (
        sb.table(SALES_TABLE).select('*')
        .eq('return', is_return)
        .order('id', desc=True).limit(50)
        .execute().data
    )
    if not rows:
        st.info('Nothing to delete.')
        return

    labels = {
        r['id']: f"#{r['id']} | {str(r.get('created_at') or '')[:10]} | "
                 f"Bill {r['bill_number']} | {r['party_name']} | {r['item']} | ₹{r['amount']}"
        for r in rows
    }
    chosen_id = st.selectbox(
        'Select the entry to delete (latest 50)',
        list(labels.keys()),
        format_func=lambda i: labels[i],
        key=f'{prefix}_del_select',
    )
    row = next(r for r in rows if r['id'] == chosen_id)

    item_name = row.get('item')
    item_index_value = itemnamelist.index(item_name)
    old_stock_data = itemstocklist[item_index_value]
    qty = row.get('qty')

    if row.get('return') == False:
        new_stock_data = old_stock_data + qty
    else: 
        new_stock_data = old_stock_data - qty

    settled = row.get(PAID_COL) or 0
    effect = balance_effect(row['amount'], settled, is_return)
    st.write(f"Party: **{row['party_name']}**")
    st.write(f"Amount: ₹{row['amount']}  |  {'Refunded' if is_return else 'Received'}: ₹{settled}")
    st.caption(f"Deleting this changes the party balance by ₹{-effect:,.2f}.")

    confirm = st.checkbox('Yes, delete this entry permanently', key=f'{prefix}_del_confirm')

    if st.button('Delete', disabled=not confirm, key=f'{prefix}_del_btn'):
        try:
            current = get_party_balance(row['party_name'])
            sb.table(SALES_TABLE).delete().eq('id', row['id']).execute()
            if current is not None:
                save_party_balance(row['party_name'], current - effect)
            else:
                st.warning('Entry deleted, but the party was not found, so no balance was changed.')
            sb.table(ITEM_TABLE).update({'stock': new_stock_data}).eq('item_name', item_name).execute()
        except APIError as e:
            st.error(f'Could not delete (error code {e.code}).')
            return
        st.rerun()

# ---------- payment in ----------
# A payment in of X always does: new_balance = old_balance + X

@st.dialog('Add Payment In')
def add_payment_in():
    if not partynamelist:
        st.warning('Add at least one party first.')
        return

    party_name = st.selectbox('Party Name', partynamelist, key='pi_party')

    # sale bills of this party (normal sales only, not returns)
    bills = (
        sb.table(SALES_TABLE).select('bill_number, amount')
        .eq('party_name', party_name).eq('return', False)
        .execute().data
    )
    bill_totals = {}
    for b in bills:
        bill_totals[b['bill_number']] = bill_totals.get(b['bill_number'], 0) + (b['amount'] or 0)

    bill_choice = st.selectbox(
        'Against Bill No. (optional)',
        [NO_BILL] + list(bill_totals.keys()),
        format_func=lambda b: b if b == NO_BILL else f'Bill {b}  (₹{bill_totals[b]:,.2f})',
        key='pi_bill',
    )

    received = st.number_input('Amount Received', min_value=0.0, step=100.0, key='pi_received')

    old_balance = get_party_balance(party_name)
    if old_balance is not None:
        new_balance = old_balance + received
        st.info(f"Current: {describe_balance(old_balance)}\n\nAfter saving: {describe_balance(new_balance)}")
        if received > 0 and new_balance > 0:
            st.warning('This is more than they owe you, so you will owe them the difference.')

    if st.button('Save Payment', key='pi_save'):
        if received <= 0:
            st.error('Amount received must be more than 0.')
            return
        if old_balance is None:
            st.error('Party not found.')
            return
        try:
            sb.table(PAYMENT_IN_TABLE).insert({
                'bill_no': None if bill_choice == NO_BILL else bill_choice,
                'party_name': party_name,
                'received': received,
            }).execute()
            save_party_balance(party_name, old_balance + received)
        except APIError as e:
            st.error(f'Could not save (error code {e.code}). Check the table and column names.')
            return
        st.rerun()


@st.dialog('Delete Payment In')
def delete_payment_in():
    rows = (
        sb.table(PAYMENT_IN_TABLE).select('*')
        .order('id', desc=True).limit(50)
        .execute().data
    )
    if not rows:
        st.info('No payments to delete.')
        return

    labels = {
        r['id']: f"#{r['id']} | {str(r.get('created_at') or '')[:10]} | {r['party_name']} | "
                 f"Bill {r.get('bill_no') or '-'} | ₹{r['received']}"
        for r in rows
    }
    chosen_id = st.selectbox(
        'Select the payment to delete (latest 50)',
        list(labels.keys()),
        format_func=lambda i: labels[i],
        key='pi_del_select',
    )
    row = next(r for r in rows if r['id'] == chosen_id)

    st.write(f"Party: **{row['party_name']}**  |  Received: ₹{row['received']}")
    st.caption(f"Deleting this adds ₹{row['received']:,.2f} back to what they owe you.")

    confirm = st.checkbox('Yes, delete this payment permanently', key='pi_del_confirm')

    if st.button('Delete Payment', disabled=not confirm, key='pi_del_btn'):
        try:
            current = get_party_balance(row['party_name'])
            sb.table(PAYMENT_IN_TABLE).delete().eq('id', row['id']).execute()
            if current is not None:
                save_party_balance(row['party_name'], current - row['received'])
            else:
                st.warning('Payment deleted, but the party was not found, so no balance was changed.')
        except APIError as e:
            st.error(f'Could not delete (error code {e.code}).')
            return
        st.rerun()

# ---------- bill download (shared by sales and sales return) ----------

def bill_download_section(rows, is_return: bool, bill_no):
    prefix = 'sret' if is_return else 'sal'

    if bill_no == 'all':
        st.info('Select a bill number above to download its bill.')
        return
    if not rows:
        return

    # the same bill number can exist for different parties
    party_names = sorted({r['party_name'] for r in rows})
    if len(party_names) > 1:
        party_name = st.selectbox(
            'This bill number exists for several parties. Choose one',
            party_names, key=f'{prefix}_bill_party')
        rows = [r for r in rows if r['party_name'] == party_name]
    else:
        party_name = party_names[0]

    rows = sorted(rows, key=lambda r: r['id'])
    if len(rows) > 15:
        st.warning('This bill has more than 15 items. Check that your bill template has room for them.')

    party = next((p for p in partydata if p['party_name'] == party_name), {})

    html_string = generatebill(
        bill_no,
        'Sales Return' if is_return else 'Sales Invoice',
        SELLER_NAME,
        SELLER_ADDRESS,
        'Buyer (Return from)' if is_return else 'Buyer (Bill to)',
        party_name,
        party.get('address') or '',
        party.get('gst_number') or '',
        party.get('phone_number') or '',
        rows[0]['created_at'],
        [r['item'] for r in rows],
        [r['qty'] for r in rows],
        [r['price_per_unit'] for r in rows],
        [r['unit'] for r in rows],
        [r['discount'] for r in rows],
        [r['amount'] for r in rows],
        SELLER_CONTACT,
        SELLER_MAIL,
    )

    file_name = f"{'sales_return' if is_return else 'sales'}_{bill_no}"

    try:
        st.download_button('⬇️ Download Bill PDF', html_to_pdf(html_string),
                           f'{file_name}.pdf', 'application/pdf', key=f'{prefix}_dl_pdf')
    except Exception as e:
        st.warning('PDF could not be created. You can download the HTML and use Print, then Save as PDF.')
        st.code(f'{type(e).__name__}: {str(e)[-800:]}')

    st.download_button('⬇️ Download Bill (HTML)', html_string,
                       f'{file_name}.html', 'text/html', key=f'{prefix}_dl_html')

# ---------- list + search + download, for one tab ----------

def bills_section(is_return: bool):
    prefix = 'sret' if is_return else 'sal'

    recent = sb.table(SALES_TABLE).select('bill_number').eq('return', is_return).execute().data
    billnos = ['all'] + sorted({r['bill_number'] for r in recent if r.get('bill_number') is not None})

    chosen = st.selectbox('Search by Bill Number', billnos, key=f'{prefix}_billno_search')

    query = sb.table(SALES_TABLE).select(*SALES_COLUMNS).eq('return', is_return)
    if chosen != 'all':
        query = query.eq('bill_number', chosen)
    data = query.order('id', desc=True).execute().data

    if data:
        st.dataframe(pd.DataFrame(data), hide_index=True)
    else:
        st.info('No sales returns yet.' if is_return else 'No sales yet.')

    bill_download_section(data, is_return, chosen)

# ---------- page ----------

sales_tab, sales_return_tab, payment_in_tab = st.tabs(['Sales', 'Sales Returns', 'Payment In'])

with sales_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Sale', key='btn_add_sale'):
            add_sale()
    with col2:
        if st.button('Delete Sale', key='btn_del_sale'):
            del_sales(False)

    st.subheader('Recent Sales')
    bills_section(is_return=False)

with sales_return_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Sales Return', key='btn_add_sret'):
            add_sales_return()
    with col2:
        if st.button('Delete Sales Return', key='btn_del_sret'):
            del_sales(True)

    st.subheader('Recent Sales Returns')
    bills_section(is_return=True)

with payment_in_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Payment In', key='btn_add_pi'):
            add_payment_in()
    with col2:
        if st.button('Delete Payment In', key='btn_del_pi'):
            delete_payment_in()

    st.subheader('Recent Payments')

    payments = sb.table(PAYMENT_IN_TABLE).select('*').order('id', desc=True).execute().data
    if payments:
        names = ['all'] + sorted({p['party_name'] for p in payments})
        chosen_party = st.selectbox('Filter by Party', names, key='pi_filter_party')
        if chosen_party != 'all':
            payments = [p for p in payments if p['party_name'] == chosen_party]

        st.metric('Total Received', f"₹ {sum(p['received'] or 0 for p in payments):,.2f}")
        st.dataframe(pd.DataFrame(payments), hide_index=True)
    else:
        st.info('No payments yet.')
