import re
import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError
from weasyprint import HTML
from modules.bill import generatebill

# ---------- your business details ----------

SELLER_NAME = 'JAY ARVINDBHAI DOBARIYA'
SELLER_ADDRESS = 'Building No./Flat No .: 36 Saurashtra Darshan Kathodara, Behind Sukan Veli Appartment, Kamrej, Surat, Gujarat 394326'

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
PURCHASE_TABLE = 'purchase'
PAYMENT_OUT_TABLE = 'payment_out'
EXPENSE = 'expences'

PAID_COL = 'amt_paid_received'   # paid (normal) / received back (return) column
STOCK_COL = 'stock'              # stock column in the items table

PURCHASE_COLUMNS = ['id', 'bill_number', 'party_name', 'contact', 'item', 'unit', 'qty',
                    'price_per_unit', 'discount', 'tax', 'amount', PAID_COL, 'created_at', 'return']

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

def stock_effect(qty, is_return) -> float:
    """How one bill changes the item's stock. The ONLY place the stock sign rule lives.
    normal purchase: +qty  -> stock goes up
    purchase return: -qty  -> stock goes down"""
    return -qty if is_return else qty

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

def get_item_stock(item_name: str):
    """Fresh stock straight from the database (None if the item doesn't exist)."""
    rows = sb.table(ITEM_TABLE).select(STOCK_COL).eq('item_name', item_name).execute().data
    if not rows:
        return None
    return float(rows[0].get(STOCK_COL) or 0)

def save_item_stock(item_name: str, new_stock: float):
    sb.table(ITEM_TABLE).update({STOCK_COL: round(new_stock, 3)}).eq('item_name', item_name).execute()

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
    unit = itemunitlist[itemindex]

    # stock in hand right now
    current_stock = get_item_stock(item) or 0.0
    st.write('Stock in hand: ', f'{current_stock:g} {unit}')

    qty = st.number_input('Quantity', min_value=0.0, key=f'{prefix}_qty')
    st.write('Unit: ', unit)

    # a return can never be more than what is in stock
    blocked = False
    if is_return:
        if current_stock <= 0:
            st.error(f'No stock of {item}, so it cannot be returned.')
            blocked = True
        elif qty > current_stock:
            st.error(f'Only {current_stock:g} {unit} in stock. You cannot return more than that.')
            blocked = True
    st.write('Stock after saving: ', f'{current_stock + stock_effect(qty, is_return):g} {unit}')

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

    if st.button('Add Return' if is_return else 'Add Data', key=f'{prefix}_save', disabled=blocked):
        if qty <= 0:
            st.error('Quantity must be more than 0.')
            return
        if old_balance is None:
            st.error('Party not found.')
            return

        # read the stock again right now, in case it changed while this window was open
        stock_now = get_item_stock(item)
        if stock_now is None:
            st.error('Item not found.')
            return
        if is_return and qty > stock_now:
            st.error(f'Only {stock_now:g} {unit} in stock now. The return was not saved.')
            return

        undo = []   # steps to reverse if a later step fails
        try:
            res = sb.table(PURCHASE_TABLE).insert({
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
            new_id = res.data[0]['id'] if res.data else None
            if new_id is not None:
                undo.append(lambda: sb.table(PURCHASE_TABLE).delete().eq('id', new_id).execute())

            save_party_balance(party_name, old_balance + balance_effect(amount, amt, is_return))
            undo.append(lambda: save_party_balance(party_name, old_balance))

            save_item_stock(item, stock_now + stock_effect(qty, is_return))
        except APIError as e:
            for step in reversed(undo):
                try:
                    step()
                except Exception:
                    pass
            st.error(f'Could not save (error code {e.code}). Check the column names, including the stock column in items.')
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
    is_return = bool(row.get('return'))

    settled = row.get(PAID_COL) or 0
    effect = balance_effect(row['amount'], settled, is_return)
    st.write(f"Party: **{row['party_name']}**")
    st.write(f"Amount: ₹{row['amount']}  |  {'Received back' if is_return else 'Paid'}: ₹{settled}")
    st.caption(f"Deleting this changes the party balance by ₹{-effect:,.2f}.")

    # deleting reverses the stock change of this entry
    qty = row.get('qty') or 0
    s_effect = stock_effect(qty, is_return)
    stock_blocked = False
    current_stock = get_item_stock(row['item'])
    if current_stock is None:
        st.warning(f"'{row['item']}' was not found in items, so its stock will not change.")
    else:
        after = current_stock - s_effect
        st.caption(f"Stock of {row['item']}: {current_stock:g} → {after:g}")
        if after < 0:
            stock_blocked = True
            st.error('This entry cannot be deleted: that stock has already been sold or returned, '
                     'so the stock would go below 0.')

    confirm = st.checkbox('Yes, delete this entry permanently')

    if st.button('Delete', disabled=(not confirm) or stock_blocked):
        step = 'deleting the entry'
        try:
            current = get_party_balance(row['party_name'])
            stock_now = get_item_stock(row['item'])
            if stock_now is not None and stock_now - s_effect < 0:
                st.error('The stock changed in the meantime and this entry can no longer be deleted.')
                return

            sb.table(PURCHASE_TABLE).delete().eq('id', row['id']).execute()

            step = 'updating the party balance'
            if current is not None:
                save_party_balance(row['party_name'], current - effect)

            step = 'updating the stock'
            if stock_now is not None:
                save_item_stock(row['item'], stock_now - s_effect)
        except APIError as e:
            st.error(f'Error while {step} (code {e.code}). Please check this party balance and the item stock.')
            return
        st.rerun()

# ---------- bill download (shared by both tabs) ----------

def bill_download_section(rows, is_return: bool, bill_no):
    prefix = 'ret' if is_return else 'pur'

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
        'Purchase Return' if is_return else 'Purchase Invoice',
        SELLER_NAME,
        SELLER_ADDRESS,
        'Seller (Return to)' if is_return else 'Seller',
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
    )

    file_name = f"{'purchase_return' if is_return else 'purchase'}_{bill_no}"

    try:
        st.download_button('⬇️ Download Bill PDF', html_to_pdf(html_string),
                           f'{file_name}.pdf', 'application/pdf', key=f'{prefix}_dl_pdf')
    except Exception as e:
        st.warning('PDF could not be created. You can download the HTML and use Print, then Save as PDF.')
        st.code(f'{type(e).__name__}: {str(e)[-800:]}')

    st.download_button('⬇️ Download Bill (HTML)', html_string,
                       f'{file_name}.html', 'text/html', key=f'{prefix}_dl_html')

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

    with st.expander('Current stock of all items'):
        stock_rows = sb.table(ITEM_TABLE).select(f'item_name, unit, {STOCK_COL}').execute().data
        if stock_rows:
            st.dataframe(pd.DataFrame(stock_rows), hide_index=True)
        else:
            st.info('No items yet.')

    st.subheader('Recent Purchases')

    recent_purchase = sb.table(PURCHASE_TABLE).select('*').eq('return', False).execute().data
    billnolist = ['all']

    for bills in recent_purchase:
        if bills['bill_number'] not in billnolist:
            billnolist.append(bills['bill_number'])

    select_by_billno = st.selectbox('Search by Bill Number', billnolist, key='pur_billno_search')
    if select_by_billno == 'all':
        purchase_data = sb.table(PURCHASE_TABLE).select(*PURCHASE_COLUMNS).eq('return', False).execute().data
    else:
        purchase_data = sb.table(PURCHASE_TABLE).select(*PURCHASE_COLUMNS).match({'bill_number': select_by_billno, 'return': False}).execute().data

    if purchase_data:
        st.dataframe(pd.DataFrame(purchase_data), hide_index=True)
    else:
        st.info('No purchases yet.')

    bill_download_section(purchase_data, False, select_by_billno)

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

    search_by_billno = st.selectbox('Search data by Bill Number', billnumlist, key='ret_billno_search')
    if search_by_billno == 'all':
        return_data = sb.table(PURCHASE_TABLE).select(*PURCHASE_COLUMNS).eq('return', True).execute().data
    else:
        return_data = sb.table(PURCHASE_TABLE).select(*PURCHASE_COLUMNS).match({'bill_number': search_by_billno, 'return': True}).execute().data

    if return_data:
        st.dataframe(pd.DataFrame(return_data), hide_index=True)
    else:
        st.info('No returns yet.')

    bill_download_section(return_data, True, search_by_billno)

# ---------- payment out ----------
# A payment out of X always does: new_balance = old_balance - X

NO_BILL = '— No specific bill —'

@st.dialog('Add Payment Out')
def add_payment():
    if not partynamelist:
        st.warning('Add at least one party first.')
        return

    party_name = st.selectbox('Party Name', partynamelist, key='po_party')

    # purchase bills of this party (normal purchases only, not returns)
    bills = (
        sb.table(PURCHASE_TABLE).select('bill_number, amount')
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
        key='po_bill',
    )

    paid = st.number_input('Amount Paid', min_value=0.0, step=100.0, key='po_paid')

    old_balance = get_party_balance(party_name)
    if old_balance is not None:
        new_balance = old_balance - paid
        st.info(f"Current: {describe_balance(old_balance)}\n\nAfter saving: {describe_balance(new_balance)}")
        if paid > 0 and new_balance < 0:
            st.warning('This is more than you owe this party, so they will owe you the difference.')

    if st.button('Save Payment', key='po_save'):
        if paid <= 0:
            st.error('Amount paid must be more than 0.')
            return
        if old_balance is None:
            st.error('Party not found.')
            return
        try:
            sb.table(PAYMENT_OUT_TABLE).insert({
                'bill_no': None if bill_choice == NO_BILL else bill_choice,
                'party_name': party_name,
                'paid': paid,
            }).execute()
            save_party_balance(party_name, old_balance - paid)
        except APIError as e:
            st.error(f'Could not save (error code {e.code}). Check the table and column names.')
            return
        st.rerun()


@st.dialog('Delete Payment Out')
def delete_payment():
    rows = (
        sb.table(PAYMENT_OUT_TABLE).select('*')
        .order('id', desc=True).limit(50)
        .execute().data
    )
    if not rows:
        st.info('No payments to delete.')
        return

    labels = {
        r['id']: f"#{r['id']} | {str(r.get('created_at') or '')[:10]} | {r['party_name']} | "
                 f"Bill {r.get('bill_no') or '-'} | ₹{r['paid']}"
        for r in rows
    }
    chosen_id = st.selectbox(
        'Select the payment to delete (latest 50)',
        list(labels.keys()),
        format_func=lambda i: labels[i],
        key='po_del_select',
    )
    row = next(r for r in rows if r['id'] == chosen_id)

    st.write(f"Party: **{row['party_name']}**  |  Paid: ₹{row['paid']}")
    st.caption(f"Deleting this adds ₹{row['paid']:,.2f} back to what you owe this party.")

    confirm = st.checkbox('Yes, delete this payment permanently', key='po_del_confirm')

    if st.button('Delete Payment', disabled=not confirm, key='po_del_btn'):
        try:
            current = get_party_balance(row['party_name'])
            sb.table(PAYMENT_OUT_TABLE).delete().eq('id', row['id']).execute()
            if current is not None:
                save_party_balance(row['party_name'], current + row['paid'])
            else:
                st.warning('Payment deleted, but the party was not found, so no balance was changed.')
        except APIError as e:
            st.error(f'Could not delete (error code {e.code}).')
            return
        st.rerun()

with payment_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Payment Out', key='btn_add_payment'):
            add_payment()
    with col2:
        if st.button('Delete Payment Out', key='btn_del_payment'):
            delete_payment()

    st.subheader('Recent Payments')

    payments = sb.table(PAYMENT_OUT_TABLE).select('*').order('id', desc=True).execute().data
    if payments:
        names = ['all'] + sorted({p['party_name'] for p in payments})
        chosen_party = st.selectbox('Filter by Party', names, key='po_filter_party')
        if chosen_party != 'all':
            payments = [p for p in payments if p['party_name'] == chosen_party]

        st.metric('Total Paid', f"₹ {sum(p['paid'] or 0 for p in payments):,.2f}")
        st.dataframe(pd.DataFrame(payments), hide_index=True)
    else:
        st.info('No payments yet.')

# ---------- expences ----------

NEW_CATEGORY = '➕ New category'

def get_expense_categories() -> list:
    rows = sb.table(EXPENSE).select('expence_category').execute().data
    return sorted({r['expence_category'] for r in rows if r.get('expence_category')})

@st.dialog('Add Expence')
def add_expense():
    categories = get_expense_categories()

    choice = st.selectbox('Expence Category', categories + [NEW_CATEGORY], key='ex_cat_select')
    if choice == NEW_CATEGORY:
        category = st.text_input('New category name', key='ex_cat_new').strip()
    else:
        category = choice

    expence_number = st.text_input('Expence Number', key='ex_number')
    item = st.text_input('Item', key='ex_item')
    qty = st.number_input('Quantity', min_value=0.0, value=1.0, key='ex_qty')
    price_per_unit = st.number_input('Price per Unit', min_value=0.0, key='ex_price')

    amount = round(qty * price_per_unit, 2)
    st.write('Amount', amount)

    if st.button('Save Expence', key='ex_save'):
        if not category:
            st.error('Please enter a category.')
            return
        if not item.strip():
            st.error('Please enter the item.')
            return
        if qty <= 0 or price_per_unit <= 0:
            st.error('Quantity and price must be more than 0.')
            return
        try:
            sb.table(EXPENSE).insert({
                'expence_category': category,
                'expence_number': expence_number.strip(),
                'item': item.strip(),
                'qty': qty,
                'price_per_unit': price_per_unit,
                'amount': amount,
            }).execute()
        except APIError as e:
            st.error(f'Could not save (error code {e.code}). Check the table and column names.')
            return
        st.rerun()


@st.dialog('Delete Expence')
def delete_expense():
    rows = (
        sb.table(EXPENSE).select('*')
        .order('id', desc=True).limit(50)
        .execute().data
    )
    if not rows:
        st.info('No expences to delete.')
        return

    labels = {
        r['id']: f"#{r['id']} | {str(r.get('created_at') or '')[:10]} | {r['expence_category']} | "
                 f"No. {r.get('expence_number') or '-'} | {r['item']} | ₹{r['amount']}"
        for r in rows
    }
    chosen_id = st.selectbox(
        'Select the expence to delete (latest 50)',
        list(labels.keys()),
        format_func=lambda i: labels[i],
        key='ex_del_select',
    )

    confirm = st.checkbox('Yes, delete this expence permanently', key='ex_del_confirm')

    if st.button('Delete Expence', disabled=not confirm, key='ex_del_btn'):
        try:
            sb.table(EXPENSE).delete().eq('id', chosen_id).execute()
        except APIError as e:
            st.error(f'Could not delete (error code {e.code}).')
            return
        st.rerun()

with expences_tab:
    col1, col2 = st.columns(2)
    with col1:
        if st.button('Add Expence', key='btn_add_expense'):
            add_expense()
    with col2:
        if st.button('Delete Expence', key='btn_del_expense'):
            delete_expense()

    st.subheader('Expences')

    search_category = st.selectbox(
        'Search by Expence Category',
        ['all'] + get_expense_categories(),
        key='ex_search_category',
    )

    query = sb.table(EXPENSE).select('*')
    if search_category != 'all':
        query = query.eq('expence_category', search_category)
    expense_rows = query.order('id', desc=True).execute().data

    if expense_rows:
        st.metric(
            'Total Expence' if search_category == 'all' else f'Total: {search_category}',
            f"₹ {sum(r['amount'] or 0 for r in expense_rows):,.2f}",
        )
        st.dataframe(pd.DataFrame(expense_rows), hide_index=True)
    else:
        st.info('No expences yet.' if search_category == 'all' else 'No expences in this category.')
