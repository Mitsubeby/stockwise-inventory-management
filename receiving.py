"""Post all lines of a reviewed delivery as one GRN and one MySQL transaction."""
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from mysql.connector import IntegrityError

from common import MAX_UNITS, field, integer, price_field, roles_required, today
from db import connection, one, write
from inventory import calculate_cost, post_line, receipt_date
from purchasing import event, order_info, purchase_costs, request_key

receiving = Blueprint("receiving", __name__)


def read_delivery(po, pr, items):
    if not po["is_active"]:
        raise ValueError("Pembekal tidak aktif. Minta Admin semak pesanan.")
    header = dict(invoice_no=field("invoice_no", "nombor invois", 50), received_on=receipt_date(),
                  remarks=field("remarks", "catatan", 255, False), supplier_id=po["supplier_id"])
    lines = []
    valid = {f"qty_{i['product_id']}" for i in items}
    if any(name.startswith("qty_") and name not in valid for name in request.form):
        raise ValueError("Semak produk dalam pesanan ini.")
    for item in items:
        pid = item["product_id"]
        if not request.form.get(f"qty_{pid}", "").strip():
            continue
        quantity = integer(f"qty_{pid}", item["sku"], 0)
        if not quantity:
            continue
        if not item["is_active"]:
            raise ValueError(f"{item['sku']} sudah tidak aktif.")
        if quantity > item["remaining"]:
            raise ValueError(f"{item['sku']} hanya berbaki {item['remaining']} unit dalam pesanan.")
        price = price_field(f"price_{pid}", f"harga invois {item['sku']}")
        balance = item["current_stock"] + quantity
        if balance > MAX_UNITS:
            raise ValueError(f"{item['sku']} melebihi had stok.")
        costs = calculate_cost(item["current_stock"], item["unit_cost"], quantity, price)
        lines.append(dict(item=item, qty=quantity, price=price, balance=balance, costs=costs))
    if not lines:
        raise ValueError("Masukkan kuantiti untuk sekurang-kurangnya satu produk yang sampai.")
    adjustment = sum((l["price"] - l["item"]["price"]) * l["qty"] for l in lines)
    projected = purchase_costs(pr["pr_id"])["total"] + adjustment
    if projected > pr["budget"]:
        raise ValueError(f"Jumlah PR termasuk baki pesanan ialah RM{projected:,.2f}, melebihi had "
                         f"RM{pr['budget']:,.2f}. Minta Manager semak had bajet PR-{pr['pr_id']}.")
    return header, lines, projected


def review_delivery(po, pr, key, header, lines, projected):
    signer = URLSafeTimedSerializer(current_app.secret_key, salt="stockwise-grn")
    snapshot = {
        "user": g.user["user_id"], "order": po["po_id"], "revision": pr["revision"], "key": key,
        "header": {k: str(v) for k, v in header.items()},
        "lines": [[l["item"]["product_id"], l["qty"], str(l["price"]), l["item"]["current_stock"],
                   str(l["item"]["unit_cost"]), l["item"]["remaining"]] for l in lines],
    }
    warning = None
    if request.form.get("action") == "confirm":
        try:
            if signer.loads(request.form.get("review", ""), max_age=1800) == snapshot:
                return None
        except BadData:
            pass
        warning = "Stok atau butiran berubah, atau semakan tamat tempoh. Semak WAC terkini dan sahkan semula."
    return render_template("buy/review.html", po=po, pr=pr, key=key, header=header, lines=lines,
                           total=sum(l["costs"]["purchase"] for l in lines), projected=projected,
                           token=signer.dumps(snapshot), warning=warning)


def save_delivery(po, pr, key, header, lines):
    grn = write("""INSERT INTO goods_receipts(po_id,received_by,invoice_no,received_on,remarks,request_key)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (po["po_id"], g.user["user_id"], header["invoice_no"], header["received_on"],
                 header["remarks"], key))
    reference = f"PO-{po['po_id']} / GRN-{grn}"
    for line in lines:
        item = line["item"]
        movement_id = post_line("IN", item["product_id"], line["qty"], reference, header["remarks"],
                                uuid4().hex, item["unit_cost"], line["costs"]["average"], line["balance"],
                                dict(header, purchase_unit_cost=line["price"]))
        write("INSERT INTO receipt_movements(grn_id,movement_id) VALUES (%s,%s)", (grn, movement_id))
        write("""UPDATE order_items SET received_qty=received_qty+%s WHERE po_id=%s AND product_id=%s""",
              (line["qty"], po["po_id"], item["product_id"]))
    remaining = one("""SELECT SUM(i.quantity-i.received_qty) AS qty FROM order_items i
                      JOIN purchase_orders o ON i.po_id=o.po_id WHERE o.pr_id=%s""", (pr["pr_id"],))["qty"]
    stage = "PARTIAL" if remaining else "COMPLETED"
    write("UPDATE purchase_requests SET stage=%s,revision=revision+1 WHERE pr_id=%s", (stage, pr["pr_id"]))
    event(pr["pr_id"], f"GRN-{grn} disahkan", f"PO-{po['po_id']} · {header['invoice_no']} · "
          f"{sum(l['qty'] for l in lines)} unit · Baki PR {remaining} unit")
    connection().commit()
    flash(f"GRN-{grn} disimpan. Stok dan WAC untuk {len(lines)} produk telah dikemas kini.", "success")
    return redirect(url_for("purchasing.order", po_id=po["po_id"], _anchor=f"grn-{grn}"))


@receiving.route("/orders/<int:po_id>/receive", methods=["GET", "POST"])
@roles_required("STAFF", "ADMIN")
def receive(po_id):
    post = request.method == "POST"
    po, pr, items = order_info(po_id, lock=post)
    if po["qty"] == po["received"]:
        abort(409)
    key = request_key() if post else uuid4().hex
    error = None
    if post and request.form.get("action") != "edit":
        try:
            if one("SELECT grn_id FROM goods_receipts WHERE request_key=%s", (key,)):
                raise ValueError("Penerimaan ini telah direkod. Semak GRN pesanan.")
            header, lines, projected = read_delivery(po, pr, items)
            review = review_delivery(po, pr, key, header, lines, projected)
            if review is not None:
                return review
            return save_delivery(po, pr, key, header, lines)
        except ValueError as exc:
            connection().rollback()
            error = str(exc)
        except IntegrityError as exc:
            connection().rollback()
            if exc.errno != 1062:
                raise
            abort(409)
    return render_template("buy/receive.html", po=po, pr=pr, lines=items, key=key, today=today(),
                           error=error, values=request.form), 422 if error else 200
