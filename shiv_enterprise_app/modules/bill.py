def generatebill(invoice_no, titlename, seller_name, seller_address, party_label, party_name, party_address, party_gstin, party_phone, invoice_date, glist, qlist, rlist, ulist, dlist, alist, seller_contact, seller_mail):
    import datetime
    import num2words

    date = invoice_date
    si__list = [" "]*15
    goods__list = [" "]*15
    quantity__list = [" "]*15
    rate__list = [" "]*15
    unit__list = [" "]*15
    discount__list = [" "]*15
    amount__list = [" "]*15

    for i in range(0, len(glist)):
        si__list[i] = i+1
        goods__list[i] = glist[i]
        quantity__list[i] = qlist[i]
        rate__list[i] = rlist[i]
        unit__list[i] = ulist[i]
        discount__list[i] = dlist[i]
        amount__list[i] = alist[i]

    total_qty = sum(qlist)
    total = sum(alist)
    words = num2words.num2words(total)
    total_words = f"{str(words).title()} Only."

    billhtml = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Invoice {invoice_no}</title>
<style>
  @page {{ size: A4; margin: 10mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Helvetica, Arial, "Liberation Sans", sans-serif; font-size: 9pt; color: #000; margin: 0; background: #fff; }}
  .page {{ width: 190mm; max-width: 100%; margin: 0 auto; }}
  h1.title {{ text-align: center; font-size: 11pt; margin: 0 0 3px 0; }}
  table {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
  td, th {{ padding: 3px 4px; vertical-align: top; }}
  .b {{ font-weight: 700; }} .i {{ font-style: italic; }}
  .r {{ text-align: right; }} .c {{ text-align: center; }} .small {{ font-size: 8pt; }}

  .head {{ border: 0.7px solid #000; }}
  .head > tbody > tr > td {{ padding: 0; }}
  .head .left {{ width: 50%; border-right: 0.7px solid #000; }}
  .seller {{ padding: 4px; border-bottom: 0.7px solid #000; font-size: 10pt; white-space: pre-line; }}
  .buyer {{ padding: 4px; min-height: 40mm; }}
  .buyer div {{ white-space: pre-line; }}
  .buyer .name {{ font-size: 10pt; font-weight: 700; margin-top: 2px; }}
  .meta td {{ border-right: 0.7px solid #000; border-bottom: 0.7px solid #000; height: 12mm; }}
  .meta td:last-child {{ border-right: none; }}
  .meta tr:last-child td {{ border-bottom: none; }}
  .meta .lbl {{ font-size: 8pt; display: block; }}
  .meta .val {{ font-size: 10pt; font-weight: 700; display: block; margin-top: 1px; }}

  .items {{ border-left: 0.7px solid #000; border-right: 0.7px solid #000; border-bottom: 0.7px solid #000; }}
  .items th {{ border: 0.7px solid #000; font-size: 8pt; font-weight: 400; text-align: center; vertical-align: middle; padding: 3px 2px; }}
  .items thead th {{ border-top: 1px solid #000; }}
  .items td {{ border-left: 0.7px solid #000; border-right: 0.7px solid #000; height: 6.2mm; }}
  .items tbody td:first-child {{ border-left: none; }}
  .items tbody td:last-child {{ border-right: none; }}
  .items tfoot td {{ border: 0.7px solid #000; padding: 4px; }}
  .items tfoot td.nl {{ border-left: none; }} .items tfoot td.nr {{ border-right: none; }}

  .foot {{ border: 0.7px solid #000; border-top: none; }}
  .foot td {{ padding: 4px; }}
  .foot .decl {{ width: 50%; font-size: 7.5pt; }}
  .foot .sig {{ width: 50%; border-left: 0.7px solid #000; text-align: right; }}
  .sign-space {{ height: 16mm; }}
  .computer {{ text-align: center; font-size: 8.5pt; margin-top: 6px; }}
  @media screen {{ body {{ background: #e5e5e5; }} .page {{ background: #fff; margin: 15px auto; padding: 10mm; box-shadow: 0 2px 12px rgba(0,0,0,.2); }} }}
</style>
</head>
<body>
<div class="page">

<h1 class="title">{titlename} Invoice</h1>

<!-- ===== HEADER ===== -->
<table class="head"><tbody><tr>
  <td class="left">
    <div class="seller"><span class="b">{seller_name}</span>
{seller_address}
{seller_contact}
{seller_mail}</div>
    <div class="buyer">
      <span class="small">{party_label}</span>
      <div class="name">{party_name}</div>
      <div>{party_address}</div>
      <div>{party_gstin}</div>
      <div>{party_phone}</div>
    </div>
  </td>
  <td>
    <table class="meta">
      <tr><td><span class="lbl">Invoice No.</span><span class="val">{invoice_no}</span></td>
          <td><span class="lbl">Dated</span><span class="val">{date}</span></td></tr>
      <tr><td><span class="lbl">Delivery Note</span><span class="val"></span></td>
          <td><span class="lbl">Mode/Terms of Payment</span><span class="val"></span></td></tr>
      <tr><td><span class="lbl">Reference No. &amp; Date.</span><span class="val"></span></td>
          <td><span class="lbl">Other References</span><span class="val"></span></td></tr>
      <tr><td><span class="lbl">Buyer's Order No.</span><span class="val"></span></td>
          <td><span class="lbl">Dated</span><span class="val"></span></td></tr>
      <tr><td><span class="lbl">Dispatch Doc No.</span><span class="val"></span></td>
          <td><span class="lbl">Delivery Note Date</span><span class="val"></span></td></tr>
      <tr><td><span class="lbl">Dispatched through</span><span class="val"></span></td>
          <td><span class="lbl">Destination</span><span class="val"></span></td></tr>
      <tr><td colspan="2"><span class="lbl">Terms of Delivery</span><span class="val"></span></td></tr>
    </table>
  </td>
</tr></tbody></table>

<!-- ===== ITEMS (15 rows, each written out) ===== -->
<table class="items">
  <colgroup>
    <col style="width:6%"><col style="width:38%"><col style="width:11%"><col style="width:12%">
    <col style="width:6%"><col style="width:10%"><col style="width:17%">
  </colgroup>
  <thead>
    <tr><th>Sl<br>No.</th><th>Description of Goods</th><th>Quantity</th><th>Rate</th>
        <th>per</th><th>Disc. (₹)</th><th>Amount</th></tr>
  </thead>
  <tbody>
    <!-- item 1 -->
    <tr>
      <td class="c">{si__list[0]}</td>
      <td class="b">{goods__list[0]}</td>
      <td class="r b">{quantity__list[0]}</td>
      <td class="r">{rate__list[0]}</td>
      <td class="c">{unit__list[0]}</td>
      <td class="r">{discount__list[0]}</td>
      <td class="r b">{amount__list[0]}</td>
    </tr>
    <!-- item 2 -->
    <tr>
      <td class="c">{si__list[1]}</td>
      <td class="b">{goods__list[1]}</td>
      <td class="r b">{quantity__list[1]}</td>
      <td class="r">{rate__list[1]}</td>
      <td class="c">{unit__list[1]}</td>
      <td class="r">{discount__list[1]}</td>
      <td class="r b">{amount__list[1]}</td>
    </tr>
    <!-- item 3 -->
    <tr>
      <td class="c">{si__list[2]}</td>
      <td class="b">{goods__list[2]}</td>
      <td class="r b">{quantity__list[2]}</td>
      <td class="r">{rate__list[2]}</td>
      <td class="c">{unit__list[2]}</td>
      <td class="r">{discount__list[2]}</td>
      <td class="r b">{amount__list[2]}</td>
    </tr>
    <!-- item 4 -->
    <tr>
      <td class="c">{si__list[3]}</td>
      <td class="b">{goods__list[3]}</td>
      <td class="r b">{quantity__list[3]}</td>
      <td class="r">{rate__list[3]}</td>
      <td class="c">{unit__list[3]}</td>
      <td class="r">{discount__list[3]}</td>
      <td class="r b">{amount__list[3]}</td>
    </tr>
    <!-- item 5 -->
    <tr>
      <td class="c">{si__list[4]}</td>
      <td class="b">{goods__list[4]}</td>
      <td class="r b">{quantity__list[4]}</td>
      <td class="r">{rate__list[4]}</td>
      <td class="c">{unit__list[4]}</td>
      <td class="r">{discount__list[4]}</td>
      <td class="r b">{amount__list[4]}</td>
    </tr>
    <!-- item 6 -->
    <tr>
      <td class="c">{si__list[5]}</td>
      <td class="b">{goods__list[5]}</td>
      <td class="r b">{quantity__list[5]}</td>
      <td class="r">{rate__list[5]}</td>
      <td class="c">{unit__list[5]}</td>
      <td class="r">{discount__list[5]}</td>
      <td class="r b">{amount__list[5]}</td>
    </tr>
    <!-- item 7 -->
    <tr>
      <td class="c">{si__list[6]}</td>
      <td class="b">{goods__list[6]}</td>
      <td class="r b">{quantity__list[6]}</td>
      <td class="r">{rate__list[6]}</td>
      <td class="c">{unit__list[6]}</td>
      <td class="r">{discount__list[6]}</td>
      <td class="r b">{amount__list[6]}</td>
    </tr>
    <!-- item 8 -->
    <tr>
      <td class="c">{si__list[7]}</td>
      <td class="b">{goods__list[7]}</td>
      <td class="r b">{quantity__list[7]}</td>
      <td class="r">{rate__list[7]}</td>
      <td class="c">{unit__list[7]}</td>
      <td class="r">{discount__list[7]}</td>
      <td class="r b">{amount__list[7]}</td>
    </tr>
    <!-- item 9 -->
    <tr>
      <td class="c">{si__list[8]}</td>
      <td class="b">{goods__list[8]}</td>
      <td class="r b">{quantity__list[8]}</td>
      <td class="r">{rate__list[8]}</td>
      <td class="c">{unit__list[8]}</td>
      <td class="r">{discount__list[8]}</td>
      <td class="r b">{amount__list[8]}</td>
    </tr>
    <!-- item 10 -->
    <tr>
      <td class="c">{si__list[9]}</td>
      <td class="b">{goods__list[9]}</td>
      <td class="r b">{quantity__list[9]}</td>
      <td class="r">{rate__list[9]}</td>
      <td class="c">{unit__list[9]}</td>
      <td class="r">{discount__list[9]}</td>
      <td class="r b">{amount__list[9]}</td>
    </tr>
    <!-- item 11 -->
    <tr>
      <td class="c">{si__list[10]}</td>
      <td class="b">{goods__list[10]}</td>
      <td class="r b">{quantity__list[10]}</td>
      <td class="r">{rate__list[10]}</td>
      <td class="c">{unit__list[10]}</td>
      <td class="r">{discount__list[10]}</td>
      <td class="r b">{amount__list[10]}</td>
    </tr>
    <!-- item 12 -->
    <tr>
      <td class="c">{si__list[11]}</td>
      <td class="b">{goods__list[11]}</td>
      <td class="r b">{quantity__list[11]}</td>
      <td class="r">{rate__list[11]}</td>
      <td class="c">{unit__list[11]}</td>
      <td class="r">{discount__list[11]}</td>
      <td class="r b">{amount__list[11]}</td>
    </tr>
    <!-- item 13 -->
    <tr>
      <td class="c">{si__list[12]}</td>
      <td class="b">{goods__list[12]}</td>
      <td class="r b">{quantity__list[12]}</td>
      <td class="r">{rate__list[12]}</td>
      <td class="c">{unit__list[12]}</td>
      <td class="r">{discount__list[12]}</td>
      <td class="r b">{amount__list[12]}</td>
    </tr>
    <!-- item 14 -->
    <tr>
      <td class="c">{si__list[13]}</td>
      <td class="b">{goods__list[13]}</td>
      <td class="r b">{quantity__list[13]}</td>
      <td class="r">{rate__list[13]}</td>
      <td class="c">{unit__list[13]}</td>
      <td class="r">{discount__list[13]}</td>
      <td class="r b">{amount__list[13]}</td>
    </tr>
    <!-- item 15 -->
    <tr>
      <td class="c">{si__list[14]}</td>
      <td class="b">{goods__list[14]}</td>
      <td class="r b">{quantity__list[14]}</td>
      <td class="r">{rate__list[14]}</td>
      <td class="c">{unit__list[14]}</td>
      <td class="r">{discount__list[14]}</td>
      <td class="r b">{amount__list[14]}</td>
    </tr>
  </tbody>
  <tfoot>
    <tr>
      <td colspan="2" class="r nl">Total</td>
      <td class="r b">{total_qty}</td>
      <td colspan="3"></td>
      <td class="r b nr">₹ {total}</td>
    </tr>
    <tr>
      <td colspan="5" class="nl"><span class="small">Amount Chargeable (in words)</span><br><span class="b">{total_words}</span></td>
      <td colspan="2" class="r nr i small">E. &amp; O.E</td>
    </tr>
  </tfoot>
</table>

<!-- ===== FOOTER ===== -->
<table class="foot"><tr>
  <td class="decl"><span class="small">Declaration</span><br>
    We declare that this invoice shows the actual price of the goods described and that all particulars are true and correct.</td>
  <td class="sig"><span class="b">for {seller_name}</span><div class="sign-space"></div>Authorised Signatory</td>
</tr></table>

<div class="computer">This is a Computer Generated Invoice</div>

</div>
</body>
</html>"""

    return billhtml
