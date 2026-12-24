import re
import datetime as dt
import streamlit as st
import pandas as pd
from supabase import Client, create_client
from postgrest.exceptions import APIError

# ---------- table names ----------

SALES_TABLE = 'sales'
PURCHASE_TABLE = 'purchase'
PAYMENT_IN_TABLE = 'payment_in'
PAYMENT_OUT_TABLE = 'payment_out'
EXPENSE_TABLE = 'expences'
PARTY_TABLE = 'parties'
ITEM_TABLE = 'items'

SALES_PAID_COL = 'amt_received_paid'      # sales table: received (sale) / refunded (return)
PURCHASE_PAID_COL = 'amt_paid_received'   # purchase table: paid (purchase) / received back (return)

# ---------- database ----------

@st.cache_resource
def init_connection() -> Client:
    url = st.secrets["SUPABASE_URL"].strip().rstrip("/")
    key = st.secrets["SUPABASE_KEY"].strip()
    return create_client(url, key)

sb = init_connection()

@st.cache_data(ttl=60, show_spinner="Loading data...")
def load_table(table: str) -> pd.DataFrame:
    return pd.DataFrame(sb.table(table).select('*').execute().data)

# ---------- helpers ----------

def tax_rate(tax) -> float:
    """'GST@18%' -> 0.18, 'IGST@0.25%' -> 0.0025, 0 / None -> 0"""
    m = re.search(r'@\s*([\d.]+)\s*%', str(tax))
    return float(m.group(1)) / 100 if m else 0.0

def inr(value) -> str:
    """12600 -> '₹ 12,600.00', 1234567.5 -> '₹ 12,34,567.50' (Indian digit grouping)."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        value = 0.0
    sign = '-' if value < 0 else ''
    whole, frac = f'{abs(value):.2f}'.split('.')
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ','.join(parts + [tail])
    return f'₹ {sign}{whole}.{frac}'

def num(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df:
        return pd.Series(0.0, index=df.index)
    return pd.to_numeric(df[col], errors='coerce').fillna(0.0)

def text(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df:
        return pd.Series('', index=df.index, dtype='object')
    return df[col].fillna('').astype(str)

def to_date(df: pd.DataFrame) -> pd.Series:
    if 'created_at' not in df:
        return pd.Series(pd.NaT, index=df.index, dtype='datetime64[ns]')
    return pd.to_datetime(df['created_at'], errors='coerce', utc=True).dt.tz_localize(None)

def prep_bills(df: pd.DataFrame, paid_col: str) -> pd.DataFrame:
    """Sales / purchase rows -> clean numbers. value = amount without tax."""
    out = pd.DataFrame(index=df.index)
    out['date'] = to_date(df)
    out['bill_number'] = text(df, 'bill_number')
    out['party_name'] = text(df, 'party_name')
    out['item'] = text(df, 'item')
    out['qty'] = num(df, 'qty')
    out['discount'] = num(df, 'discount')
    out['amount'] = num(df, 'amount')
    out['paid'] = num(df, paid_col)
    if 'return' in df:
        out['is_return'] = df['return'].fillna(False).astype(bool)
    else:
        out['is_return'] = pd.Series(False, index=df.index)
    out['tax_label'] = text(df, 'tax').replace('', '0')
    out['rate'] = out['tax_label'].map(tax_rate).astype(float)
    out['value'] = out['amount'] / (1 + out['rate'])
    out['tax_amount'] = out['amount'] - out['value']
    out['sign'] = 1 - 2 * out['is_return'].astype(int)
    out['s_value'] = out['value'] * out['sign']
    out['s_qty'] = out['qty'] * out['sign']
    out['s_tax'] = out['tax_amount'] * out['sign']
    out['s_paid'] = out['paid'] * out['sign']
    return out

def prep_pay(df: pd.DataFrame, col: str) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out['date'] = to_date(df)
    out['party_name'] = text(df, 'party_name')
    out['bill_no'] = text(df, 'bill_no')
    out['amount'] = num(df, col)
    return out

def prep_expenses(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out['date'] = to_date(df)
    out['category'] = text(df, 'expence_category').replace('', 'Uncategorised')
    out['expence_number'] = text(df, 'expence_number')
    out['item'] = text(df, 'item')
    out['qty'] = num(df, 'qty')
    out['price_per_unit'] = num(df, 'price_per_unit')
    out['amount'] = num(df, 'amount')
    return out

def monthly(df: pd.DataFrame, col: str) -> pd.Series:
    d = df.dropna(subset=['date'])
    s = d.groupby(d['date'].dt.to_period('M'))[col].sum()
    s.index = s.index.astype(str)
    return s.astype(float)

def avg_cost_per_item(pur: pd.DataFrame) -> pd.Series:
    """Weighted average purchase cost (without tax) per item, after purchase returns."""
    g = pur.groupby('item')[['s_value', 's_qty']].sum()
    net_cost = (g['s_value'] / g['s_qty']).where(g['s_qty'] > 0)
    bought = pur[~pur['is_return']].groupby('item')[['value', 'qty']].sum()
    fallback = (bought['value'] / bought['qty']).where(bought['qty'] > 0)
    return net_cost.combine_first(fallback).astype(float)

def show_table(df, csv_name=None, key=None):
    if df is None or df.empty:
        st.info('No data for this period.')
        return
    df = df.copy()
    for c in df.select_dtypes('datetime').columns:
        df[c] = df[c].dt.strftime('%Y-%m-%d')
    num_cols = df.select_dtypes('number').columns
    df[num_cols] = df[num_cols].round(2)
    st.dataframe(df, hide_index=True)
    if csv_name:
        st.download_button('⬇️ Download CSV', df.to_csv(index=False).encode('utf-8'),
                           csv_name, 'text/csv', key=key or f'dl_{csv_name}')

# ---------- load everything ----------

st.header('📈 Business Report')

if st.button('🔄 Refresh data', key='rep_refresh'):
    st.cache_data.clear()
    st.rerun()

try:
    raw_sales = load_table(SALES_TABLE)
    raw_purchase = load_table(PURCHASE_TABLE)
    raw_pin = load_table(PAYMENT_IN_TABLE)
    raw_pout = load_table(PAYMENT_OUT_TABLE)
    raw_exp = load_table(EXPENSE_TABLE)
    raw_party = load_table(PARTY_TABLE)
    raw_item = load_table(ITEM_TABLE)
except APIError as e:
    st.error(f'Could not load the data (error code {e.code}). Check that every table name exists in Supabase.')
    st.stop()

sal = prep_bills(raw_sales, SALES_PAID_COL)
pur = prep_bills(raw_purchase, PURCHASE_PAID_COL)
pin = prep_pay(raw_pin, 'received')
pout = prep_pay(raw_pout, 'paid')
exp = prep_expenses(raw_exp)

party_df = pd.DataFrame({
    'party_name': text(raw_party, 'party_name'),
    'phone': text(raw_party, 'phone_number'),
    'balance': num(raw_party, 'balance'),
})
party_balance = party_df.groupby('party_name')['balance'].sum()

avg_cost = avg_cost_per_item(pur)
sal['cogs'] = sal['s_qty'] * sal['item'].map(avg_cost).fillna(0.0)

# ---------- period selector ----------

today = dt.date.today()
all_dates = pd.concat([d['date'] for d in (sal, pur, pin, pout, exp)]).dropna()
data_min = all_dates.min().date() if not all_dates.empty else today
data_max = all_dates.max().date() if not all_dates.empty else today

first_of_month = today.replace(day=1)
last_month_end = first_of_month - dt.timedelta(days=1)
fy_year = today.year if today.month >= 4 else today.year - 1

presets = {
    'All time': (data_min, max(data_max, today)),
    'This month': (first_of_month, today),
    'Last month': (last_month_end.replace(day=1), last_month_end),
    'This financial year': (dt.date(fy_year, 4, 1), today),
}

choice = st.selectbox('Period', list(presets) + ['Custom'], key='rep_period')
if choice == 'Custom':
    c1, c2 = st.columns(2)
    start = c1.date_input('From', value=data_min, key='rep_from')
    end = c2.date_input('To', value=max(data_max, today), key='rep_to')
else:
    start, end = presets[choice]

if start > end:
    st.error('The start date must be on or before the end date.')
    st.stop()

st.caption(f'Showing {start:%d %b %Y} to {end:%d %b %Y}')

start_ts = pd.Timestamp(start)
end_ts = pd.Timestamp(end) + pd.Timedelta(days=1)

def in_range(df: pd.DataFrame) -> pd.DataFrame:
    return df[(df['date'] >= start_ts) & (df['date'] < end_ts)]

sal_r, pur_r, pin_r, pout_r, exp_r = (in_range(d) for d in (sal, pur, pin, pout, exp))

undated = sum(int(d['date'].isna().sum()) for d in (sal, pur, pin, pout, exp))
if undated:
    st.warning(f'{undated} record(s) have no date (created_at), so they are left out of every period. '
               'Fill in their dates in Supabase to include them.')

# ---------- headline numbers ----------

gross_sales = sal_r.loc[~sal_r['is_return'], 'value'].sum()
sales_returns = sal_r.loc[sal_r['is_return'], 'value'].sum()
net_sales = gross_sales - sales_returns
cogs = sal_r['cogs'].sum()
gross_profit = net_sales - cogs
expenses_total = exp_r['amount'].sum()
net_profit = gross_profit - expenses_total
margin = net_profit / net_sales * 100 if net_sales else 0.0

net_purchases = pur_r['s_value'].sum()

total_receivable = -party_df.loc[party_df['balance'] < 0, 'balance'].sum()
total_payable = party_df.loc[party_df['balance'] > 0, 'balance'].sum()

cash_in_sales = sal_r.loc[~sal_r['is_return'], 'paid'].sum()
cash_in_payments = pin_r['amount'].sum()
cash_in_pur_returns = pur_r.loc[pur_r['is_return'], 'paid'].sum()
cash_in = cash_in_sales + cash_in_payments + cash_in_pur_returns

cash_out_purchases = pur_r.loc[~pur_r['is_return'], 'paid'].sum()
cash_out_payments = pout_r['amount'].sum()
cash_out_sal_returns = sal_r.loc[sal_r['is_return'], 'paid'].sum()
cash_out = cash_out_purchases + cash_out_payments + cash_out_sal_returns + expenses_total

sold_items = set(sal_r['item'])
missing_cost = sorted(i for i in sold_items if i and not avg_cost.get(i, 0) > 0)

# ---------- tabs ----------

tab_over, tab_sales, tab_pur, tab_party, tab_stock, tab_exp, tab_gst, tab_cash = st.tabs([
    'Overview', 'Sales', 'Purchases', 'Parties', 'Items & Stock', 'Expences', 'GST', 'Cash Flow'])

# ===== Overview =====
with tab_over:
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric('Net Sales', inr(net_sales), help='Sales minus sales returns, without tax')
    k2.metric('Cost of Goods Sold', inr(cogs), help='Quantity sold x average purchase cost')
    k3.metric('Gross Profit', inr(gross_profit))
    k4.metric('Expences', inr(expenses_total))
    k5.metric('Net Profit', inr(net_profit), delta=f'{margin:.1f}% margin' if net_sales else None)

    k6, k7, k8, k9, k10 = st.columns(5)
    k6.metric('Receivable (now)', inr(total_receivable), help='What customers owe you, from party balances')
    k7.metric('Payable (now)', inr(total_payable), help='What you owe suppliers, from party balances')
    k8.metric('Cash In', inr(cash_in))
    k9.metric('Cash Out', inr(cash_out))
    k10.metric('Net Cash Flow', inr(cash_in - cash_out))

    st.subheader('Profit and Loss')
    pl = pd.DataFrame([
        ('Sales (without tax)', gross_sales),
        ('Less: Sales returns', -sales_returns),
        ('Net sales', net_sales),
        ('Less: Cost of goods sold', -cogs),
        ('Gross profit', gross_profit),
        ('Less: Expences', -expenses_total),
        ('Net profit', net_profit),
    ], columns=['Particulars', 'Amount (₹)'])
    st.dataframe(pl, hide_index=True,
                 column_config={'Amount (₹)': st.column_config.NumberColumn(format='%.2f')})

    st.subheader('Month by month')
    trend = pd.concat([
        monthly(sal_r, 's_value').rename('Net Sales'),
        monthly(pur_r, 's_value').rename('Net Purchases'),
        monthly(sal_r, 'cogs').rename('COGS'),
        monthly(exp_r, 'amount').rename('Expences'),
    ], axis=1).fillna(0.0).sort_index()
    if trend.empty:
        st.info('No dated records in this period.')
    else:
        trend['Profit'] = trend['Net Sales'] - trend['COGS'] - trend['Expences']
        st.bar_chart(trend[['Net Sales', 'Net Purchases', 'Expences', 'Profit']])
        show_table(trend.reset_index(names='Month'), 'monthly_summary.csv', 'dl_monthly')

    st.subheader('Highlights')
    notes = []
    if not sal_r.empty:
        by_item = sal_r.groupby('item')['s_value'].sum().sort_values(ascending=False)
        by_cust = sal_r.groupby('party_name')['s_value'].sum().sort_values(ascending=False)
        if not by_item.empty:
            notes.append(f'Top selling item: **{by_item.index[0]}** ({inr(by_item.iloc[0])})')
        if not by_cust.empty:
            notes.append(f'Top customer: **{by_cust.index[0]}** ({inr(by_cust.iloc[0])})')
    if not pur_r.empty:
        by_sup = pur_r.groupby('party_name')['s_value'].sum().sort_values(ascending=False)
        if not by_sup.empty:
            notes.append(f'Top supplier: **{by_sup.index[0]}** ({inr(by_sup.iloc[0])})')
    if not exp_r.empty:
        by_cat = exp_r.groupby('category')['amount'].sum().sort_values(ascending=False)
        notes.append(f'Biggest expence category: **{by_cat.index[0]}** ({inr(by_cat.iloc[0])})')
    if total_receivable > 0:
        owed = party_df[party_df['balance'] < 0].sort_values('balance')
        notes.append(f'Largest amount to receive: **{owed.iloc[0]["party_name"]}** ({inr(-owed.iloc[0]["balance"])})')
    if total_payable > 0:
        owe = party_df[party_df['balance'] > 0].sort_values('balance', ascending=False)
        notes.append(f'Largest amount to pay: **{owe.iloc[0]["party_name"]}** ({inr(owe.iloc[0]["balance"])})')
    if notes:
        for n in notes:
            st.markdown(f'- {n}')
    else:
        st.info('Nothing to highlight yet.')

    with st.expander('How these numbers are worked out'):
        st.markdown(
            '- **Sales and purchases are shown without tax.** Tax is taken out of each amount using the '
            'percentage in the tax label (for example GST@18%).\n'
            '- **Cost of goods sold** = quantity sold x the item\'s average purchase cost, worked out from '
            'all your purchases (after purchase returns). It is not limited to the selected period.\n'
            '- **Net profit** = net sales - cost of goods sold - expences. Expences are taken as paid on their date.\n'
            '- **Receivable and Payable** come from the party balances as they are now, not from the period.\n'
            '- **Cash in / out** counts only money actually received or paid: amounts entered on bills, '
            'Payment In, Payment Out, refunds and expences.'
        )
    if missing_cost:
        st.warning('No purchase cost found for these sold items, so their profit is overstated: '
                   + ', '.join(missing_cost[:15]) + ('...' if len(missing_cost) > 15 else ''))

# ===== Sales =====
with tab_sales:
    st.subheader('Sales')
    normal = sal_r[~sal_r['is_return']]
    bills = normal.groupby(['bill_number', 'party_name']).ngroups
    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric('Net Sales', inr(net_sales))
    s2.metric('Sales Returns', inr(sales_returns))
    s3.metric('Bills', bills)
    s4.metric('Average Bill', inr(gross_sales / bills if bills else 0))
    s5.metric('Discount Given', inr(normal['discount'].sum()))

    if sal_r.empty:
        st.info('No sales in this period.')
    else:
        st.markdown('**Sales by month**')
        st.bar_chart(monthly(sal_r, 's_value'))

        st.markdown('**Top customers**')
        cust = sal_r.groupby('party_name').agg(
            net_sales=('s_value', 'sum'), received_at_billing=('s_paid', 'sum'),
            bills=('bill_number', 'nunique')).sort_values('net_sales', ascending=False)
        cust['balance_now'] = party_balance.reindex(cust.index).fillna(0.0)
        show_table(cust.head(15).reset_index(), 'top_customers.csv', 'dl_cust')
        st.caption('Balance now: below 0 means they owe you, above 0 means you owe them.')

        st.markdown('**Items sold and their profit**')
        items_sold = sal_r.groupby('item').agg(
            qty=('s_qty', 'sum'), net_sales=('s_value', 'sum'), cogs=('cogs', 'sum'))
        items_sold['gross_profit'] = items_sold['net_sales'] - items_sold['cogs']
        items_sold['margin_%'] = (items_sold['gross_profit'] / items_sold['net_sales'] * 100
                                  ).where(items_sold['net_sales'] != 0, 0.0)
        show_table(items_sold.sort_values('net_sales', ascending=False).reset_index(),
                   'items_sold.csv', 'dl_items_sold')

        with st.expander('All sales in this period'):
            cols = ['date', 'bill_number', 'party_name', 'item', 'qty', 'amount', 'paid', 'is_return']
            show_table(sal_r[cols].sort_values('date', ascending=False), 'sales_period.csv', 'dl_sales_rows')

# ===== Purchases =====
with tab_pur:
    st.subheader('Purchases')
    pn = pur_r[~pur_r['is_return']]
    p_returns = pur_r.loc[pur_r['is_return'], 'value'].sum()
    pbills = pn.groupby(['bill_number', 'party_name']).ngroups
    p1, p2, p3, p4 = st.columns(4)
    p1.metric('Net Purchases', inr(net_purchases))
    p2.metric('Purchase Returns', inr(p_returns))
    p3.metric('Bills', pbills)
    p4.metric('Average Bill', inr(pn['value'].sum() / pbills if pbills else 0))

    if pur_r.empty:
        st.info('No purchases in this period.')
    else:
        st.markdown('**Purchases by month**')
        st.bar_chart(monthly(pur_r, 's_value'))

        st.markdown('**Top suppliers**')
        sup = pur_r.groupby('party_name').agg(
            net_purchases=('s_value', 'sum'), paid_at_billing=('s_paid', 'sum'),
            bills=('bill_number', 'nunique')).sort_values('net_purchases', ascending=False)
        sup['balance_now'] = party_balance.reindex(sup.index).fillna(0.0)
        show_table(sup.head(15).reset_index(), 'top_suppliers.csv', 'dl_sup')

        st.markdown('**Items bought**')
        bought = pur_r.groupby('item').agg(qty=('s_qty', 'sum'), net_purchases=('s_value', 'sum'))
        bought['avg_rate'] = (bought['net_purchases'] / bought['qty']).where(bought['qty'] != 0, 0.0)
        show_table(bought.sort_values('net_purchases', ascending=False).reset_index(),
                   'items_bought.csv', 'dl_items_bought')

        with st.expander('All purchases in this period'):
            cols = ['date', 'bill_number', 'party_name', 'item', 'qty', 'amount', 'paid', 'is_return']
            show_table(pur_r[cols].sort_values('date', ascending=False), 'purchases_period.csv', 'dl_pur_rows')

# ===== Parties =====
with tab_party:
    st.subheader('Party balances (as of now)')
    r1, r2 = st.columns(2)
    with r1:
        st.markdown(f'**To receive: {inr(total_receivable)}**')
        recv = party_df[party_df['balance'] < 0].assign(amount=lambda d: -d['balance'])
        recv = recv.sort_values('amount', ascending=False)[['party_name', 'phone', 'amount']]
        show_table(recv, 'to_receive.csv', 'dl_recv')
    with r2:
        st.markdown(f'**To pay: {inr(total_payable)}**')
        pay = party_df[party_df['balance'] > 0].rename(columns={'balance': 'amount'})
        pay = pay.sort_values('amount', ascending=False)[['party_name', 'phone', 'amount']]
        show_table(pay, 'to_pay.csv', 'dl_pay')

    st.subheader('Party summary for this period')
    ps = pd.concat([
        sal_r.groupby('party_name')['s_value'].sum().rename('Net sales'),
        pur_r.groupby('party_name')['s_value'].sum().rename('Net purchases'),
        pin_r.groupby('party_name')['amount'].sum().rename('Payments received'),
        pout_r.groupby('party_name')['amount'].sum().rename('Payments made'),
    ], axis=1).fillna(0.0)
    ps['Balance now'] = party_balance.reindex(ps.index).fillna(0.0)
    ps = ps.reset_index(names='party_name')
    show_table(ps.sort_values('Net sales', ascending=False), 'party_summary.csv', 'dl_party_sum')

# ===== Items & Stock =====
with tab_stock:
    st.subheader('Stock position (all time)')
    names = set(text(raw_item, 'item_name')) | set(sal['item']) | set(pur['item'])
    names = sorted(n for n in names if n)

    stock = pd.DataFrame({
        'purchased': pur[~pur['is_return']].groupby('item')['qty'].sum(),
        'purchase_returned': pur[pur['is_return']].groupby('item')['qty'].sum(),
        'sold': sal[~sal['is_return']].groupby('item')['qty'].sum(),
        'sales_returned': sal[sal['is_return']].groupby('item')['qty'].sum(),
    }).reindex(names).fillna(0.0)
    stock['in_stock'] = (stock['purchased'] - stock['purchase_returned']
                         - stock['sold'] + stock['sales_returned'])
    stock['avg_cost'] = avg_cost.reindex(stock.index).fillna(0.0)
    stock['stock_value'] = stock['in_stock'].clip(lower=0) * stock['avg_cost']

    low_limit = st.number_input('Low stock limit (quantity)', min_value=0.0, value=5.0, key='rep_low')

    def status(q):
        if q < 0:
            return 'Negative - check entries'
        if q == 0:
            return 'Out of stock'
        if q <= low_limit:
            return 'Low'
        return 'OK'

    stock['status'] = stock['in_stock'].map(status)

    st1, st2, st3 = st.columns(3)
    st1.metric('Stock Value', inr(stock['stock_value'].sum()), help='Quantity in stock x average cost, without tax')
    st2.metric('Items Out / Low', int((stock['status'].isin(['Out of stock', 'Low'])).sum()))
    st3.metric('Items With Negative Stock', int((stock['in_stock'] < 0).sum()),
               help='Sold more than purchased, so a purchase or sale entry may be missing')

    if stock.empty:
        st.info('No items yet.')
    else:
        show_table(stock.reset_index(names='item').sort_values('stock_value', ascending=False),
                   'stock.csv', 'dl_stock')

        slow = stock[(stock['in_stock'] > 0) & (~stock.index.isin(sold_items))]
        st.markdown('**In stock but not sold in this period**')
        show_table(slow[['in_stock', 'avg_cost', 'stock_value']].reset_index(names='item')
                   .sort_values('stock_value', ascending=False), 'not_moving.csv', 'dl_slow')

# ===== Expences =====
with tab_exp:
    st.subheader('Expences')
    e1, e2, e3 = st.columns(3)
    e1.metric('Total Expences', inr(expenses_total))
    e2.metric('Entries', len(exp_r))
    e3.metric('Categories', exp_r['category'].nunique())

    if exp_r.empty:
        st.info('No expences in this period.')
    else:
        by_category = exp_r.groupby('category')['amount'].sum().sort_values(ascending=False)
        st.markdown('**By category**')
        st.bar_chart(by_category)
        cat_table = by_category.reset_index()
        cat_table['share_%'] = cat_table['amount'] / cat_table['amount'].sum() * 100
        show_table(cat_table, 'expences_by_category.csv', 'dl_exp_cat')

        st.markdown('**By month**')
        st.bar_chart(monthly(exp_r, 'amount'))

        with st.expander('All expences in this period'):
            show_table(exp_r.sort_values('date', ascending=False), 'expences_period.csv', 'dl_exp_rows')

# ===== GST =====
with tab_gst:
    st.subheader('GST summary (estimate)')
    output_tax = sal_r['s_tax'].sum()
    input_tax = pur_r['s_tax'].sum()
    net_tax = output_tax - input_tax
    g1, g2, g3 = st.columns(3)
    g1.metric('Tax Collected on Sales', inr(output_tax))
    g2.metric('Tax Paid on Purchases', inr(input_tax))
    g3.metric('Net Tax Payable' if net_tax >= 0 else 'Net Tax Credit', inr(abs(net_tax)))

    def tax_breakdown(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame()
        t = df.groupby('tax_label').agg(taxable_value=('s_value', 'sum'), tax=('s_tax', 'sum'))
        return t.reset_index().rename(columns={'tax_label': 'tax_rate'})

    st.markdown('**Sales by tax rate**')
    show_table(tax_breakdown(sal_r), 'gst_sales.csv', 'dl_gst_s')
    st.markdown('**Purchases by tax rate**')
    show_table(tax_breakdown(pur_r), 'gst_purchases.csv', 'dl_gst_p')
    st.caption('This is an estimate worked out from the tax labels on your bills. IGST and GST are added '
               'together, and it is not a GST return. Check it with your accountant before filing.')

# ===== Cash Flow =====
with tab_cash:
    st.subheader('Cash flow')
    cf = pd.DataFrame([
        ('Received on sale bills', cash_in_sales, 'In'),
        ('Payments received (Payment In)', cash_in_payments, 'In'),
        ('Received back on purchase returns', cash_in_pur_returns, 'In'),
        ('Paid on purchase bills', cash_out_purchases, 'Out'),
        ('Payments made (Payment Out)', cash_out_payments, 'Out'),
        ('Refunded on sales returns', cash_out_sal_returns, 'Out'),
        ('Expences', expenses_total, 'Out'),
    ], columns=['Particulars', 'Amount (₹)', 'Direction'])
    c1, c2, c3 = st.columns(3)
    c1.metric('Cash In', inr(cash_in))
    c2.metric('Cash Out', inr(cash_out))
    c3.metric('Net Cash Flow', inr(cash_in - cash_out))
    st.dataframe(cf, hide_index=True,
                 column_config={'Amount (₹)': st.column_config.NumberColumn(format='%.2f')})

    events = pd.concat([
        pd.DataFrame({'date': sal_r['date'],
                      'in': sal_r['paid'].where(~sal_r['is_return'], 0.0),
                      'out': sal_r['paid'].where(sal_r['is_return'], 0.0)}),
        pd.DataFrame({'date': pin_r['date'], 'in': pin_r['amount'], 'out': 0.0}),
        pd.DataFrame({'date': pur_r['date'],
                      'in': pur_r['paid'].where(pur_r['is_return'], 0.0),
                      'out': pur_r['paid'].where(~pur_r['is_return'], 0.0)}),
        pd.DataFrame({'date': pout_r['date'], 'in': 0.0, 'out': pout_r['amount']}),
        pd.DataFrame({'date': exp_r['date'], 'in': 0.0, 'out': exp_r['amount']}),
    ])
    if events.empty:
        st.info('No cash movements in this period.')
    else:
        m = pd.concat([monthly(events, 'in').rename('Cash In'),
                       monthly(events, 'out').rename('Cash Out')], axis=1).fillna(0.0).sort_index()
        m['Net'] = m['Cash In'] - m['Cash Out']
        st.bar_chart(m[['Cash In', 'Cash Out', 'Net']])
        show_table(m.reset_index(names='Month'), 'cash_flow_monthly.csv', 'dl_cash')
