"""Invoice helpers: build the data, fill invoice_template.html, convert to PDF.

Keep this file and invoice_template.html in the same folder as app.py.
"""
import re
from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

BASE = Path(__file__).parent

# ----- your business details: edit these once -----
SELLER = {
    "name": "Arun Traders",
    "address": "",     # e.g. "Shop 12, Market Road, Surat - 395003"
    "gstin": "",
    "phone": "",
}

MIN_ROWS = 12          # the item table is padded with blank rows up to this many


# ---------------------------------------------------------------- formatting

def inr(value) -> str:
    """12600 -> '12,600.00', 1234567.5 -> '12,34,567.50' (Indian digit grouping)."""
    try:
        value = float(value or 0)
    except (TypeError, ValueError):
        value = 0.0
    sign = "-" if value < 0 else ""
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{sign}{whole}.{frac}"


def num_text(x) -> str:
    """600.0 -> '600', 2.5 -> '2.5'"""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return str(x)
    return str(int(x)) if x == int(x) else f"{x:g}"


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _below_1000(n: int) -> str:
    words = []
    if n >= 100:
        words.append(_ONES[n // 100] + " Hundred")
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10] + (" " + _ONES[n % 10] if n % 10 else ""))
    elif n > 0:
        words.append(_ONES[n])
    return " ".join(words)


def _int_words(n: int) -> str:
    if n == 0:
        return "Zero"
    parts = []
    for size, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1_000, "Thousand")):
        if n >= size:
            parts.append(_below_1000(n // size) + " " + name)
            n %= size
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def amount_in_words(amount) -> str:
    """12600 -> 'INR Twelve Thousand Six Hundred Only'"""
    amount = round(float(amount or 0), 2)
    rupees = int(amount)
    paise = int(round((amount - rupees) * 100))
    text = "INR " + _int_words(rupees)
    if paise:
        text += " and " + _int_words(paise) + " Paise"
    return text + " Only"


def tax_percent(tax) -> float:
    """'GST@18%' -> 18, 'IGST@0.25%' -> 0.25, 0/None -> 0"""
    m = re.search(r"@\s*([\d.]+)\s*%", str(tax))
    return float(m.group(1)) if m else 0.0


def pretty_date(value) -> str:
    """'2026-08-25' -> '25-Aug-26'"""
    try:
        if isinstance(value, (date, datetime)):
            d = value
        else:
            d = datetime.strptime(str(value)[:10], "%Y-%m-%d")
        return d.strftime("%d-%b-%y")
    except ValueError:
        return str(value or "")


# ------------------------------------------------------------------ building

def build_invoice_context(rows, party=None, seller=None, extra=None, title="INVOICE"):
    """rows  : the sales rows of ONE bill (same bill_number), return == False
       party : optional dict from the parties table (address, gst_no, phone_number ...)
       extra : optional dict for the small header boxes, e.g. {"payment_terms": "Cash"}"""
    if not rows:
        raise ValueError("No rows to build an invoice from.")
    party = party or {}
    first = rows[0]

    items = []
    for r in rows:
        items.append({
            "description": r.get("item", ""),
            "qty_text": num_text(r.get("qty", 0)),
            "qty": float(r.get("qty") or 0),
            "unit": r.get("unit", ""),
            "rate": r.get("price_per_unit", 0),
            "discount": r.get("discount", 0),
            "tax_pct": num_text(tax_percent(r.get("tax"))) if tax_percent(r.get("tax")) else "",
            "amount": r.get("amount", 0),
        })

    total = round(sum(float(i["amount"] or 0) for i in items), 2)
    units = {i["unit"] for i in items}
    total_qty = sum(i["qty"] for i in items)
    total_qty_text = f"{num_text(total_qty)} {units.pop()}" if len(units) == 1 else ""

    blank_keys = ["delivery_note", "payment_terms", "reference", "other_reference", "order_no",
                  "order_date", "dispatch_doc", "delivery_note_date", "dispatched_through",
                  "destination", "delivery_terms"]
    extra_all = {k: "" for k in blank_keys}
    extra_all.update(extra or {})

    return {
        "title": title,
        "seller": seller or SELLER,
        "buyer": {
            "name": first.get("party_name", ""),
            "address": party.get("address", ""),
            "gstin": party.get("gst_no", ""),
            "phone": first.get("contact") or party.get("phone_number", ""),
        },
        "invoice_no": first.get("bill_number", ""),
        "date": pretty_date(first.get("created_at")),
        "extra": extra_all,
        "items": items,
        "blank_rows": max(0, MIN_ROWS - len(items)),
        "total": total,
        "total_qty_text": total_qty_text,
        "total_words": amount_in_words(total),
    }


def render_invoice_html(context: dict) -> str:
    env = Environment(loader=FileSystemLoader(BASE), autoescape=select_autoescape(["html"]))
    env.filters["inr"] = inr
    return env.get_template("invoice_template.html").render(**context)


def html_to_pdf(html: str) -> bytes:
    """Needs WeasyPrint (see requirements.txt / packages.txt)."""
    from weasyprint import HTML          # imported here so the app still runs without it
    return HTML(string=html).write_pdf()
