"""Stock is posted only after validation and a current, server-calculated receipt preview."""
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from mysql.connector import IntegrityError

from common import MAX_UNITS, field, integer, price_field, query_id, roles_required, today
from db import connection, one, rows, write
from procurement import RECEIVABLE, SUMMARY
from purchasing import order_list

inventory = Blueprint("inventory", __name__)


def calculate_cost(stock, cost, quantity, price):
    # Keep extra digits for subsequent receipts. Currency formatting happens in the view.
    with localcontext() as ctx:
        ctx.prec = 48
        previous = stock * cost
        purchase = quantity * price
        total = previous + purchase
        average = (total / (stock + quantity)).quantize(Decimal("1e-16"), rounding=ROUND_HALF_UP)
    return dict(previous=previous, purchase=purchase, total=total, average=average)


def order_for_receipt(quote_id, lock=False):
    if not quote_id:
        return None
    order = one(SUMMARY + " WHERE q.quote_id=%s" + (" FOR UPDATE OF q" if lock else ""), (quote_id,))
    if not order:
        abort(404)
    if order["status"] not in RECEIVABLE:
        abort(409)
    return order


def receipt_date():
    try:
        received = date.fromisoformat(request.form.get("received_on", ""))
    except ValueError:
        raise ValueError("Pilih tarikh penerimaan yang sah.") from None
    if received.year < 1000 or received > today():
        raise ValueError("Semak tarikh penerimaan. Gunakan hari ini atau tarikh sebelumnya.")
    return received


def read_receipt(order):
    price = price_field("purchase_unit_cost")
    invoice = field("invoice_no", "nombor invois", 50)
    received = receipt_date()
    supplier_id = order["selected_supplier_id"]
    supplier = one("SELECT name FROM suppliers WHERE supplier_id=%s AND is_active=1 FOR SHARE",
                   (supplier_id,))
    if not supplier:
        raise ValueError("Pilih pembekal aktif.")
    return dict(supplier_id=supplier_id, supplier=supplier["name"], purchase_unit_cost=price,
                invoice_no=invoice, received_on=received)


def review_receipt(product, order, movement, costs):
    # Bind the confirmation to the reviewed input and balance, even across multiple tabs.
    signer = URLSafeTimedSerializer(current_app.secret_key, salt="stockwise-receipt")
    snapshot = {key: str(value) for key, value in movement.items()}
    snapshot.update(user=g.user["user_id"], stock=product["current_stock"],
                    wac=str(product["unit_cost"]), remaining=order["remaining"] if order else None)
    warning = None
    if request.form.get("action") == "confirm":
        try:
            if signer.loads(request.form.get("review", ""), max_age=1800) == snapshot:
                return None
        except BadData:
            pass
        warning = "Maklumat berubah atau semakan tamat tempoh. Semak jumlah baharu sebelum sahkan."
    return render_template("review.html", product=product, order=order, m=movement,
                           costs=costs, token=signer.dumps(snapshot), warning=warning)


def post_line(kind, product_id, quantity, reference, remarks, key, cost, after, balance,
              receipt, quote_id=None):
    """Caller locks the product and commits only after the entire document succeeds."""
    movement_id = write("""
        INSERT INTO stock_movements
        (product_id,user_id,supplier_id,movement_type,quantity,reference_no,remarks,request_key,
         quote_id,invoice_no,received_on,purchase_unit_cost,wac_before,wac_after,balance_after)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (product_id, g.user["user_id"], receipt.get("supplier_id"), kind, quantity, reference or None,
          remarks or None, key, quote_id, receipt.get("invoice_no"), receipt.get("received_on"),
          receipt.get("purchase_unit_cost"), cost, after, balance))
    write("UPDATE products SET current_stock=%s,unit_cost=%s WHERE product_id=%s", (balance, after, product_id))
    return movement_id


def record_movement(kind, order, key):
    product_id = order["product_id"] if order else integer("product_id", "Produk")
    quantity = integer("quantity", "Kuantiti")
    incoming = kind == "IN"
    remarks = field("remarks", "catatan" if incoming else "tujuan pengeluaran", 255, not incoming)
    reference = field("reference_no", "nombor rujukan", 50, False)
    product = one("""
        SELECT sku,product_name,current_stock,unit_cost,is_active FROM products
        WHERE product_id=%s FOR UPDATE
    """, (product_id,))
    if not product or not product["is_active"]:
        raise ValueError("Produk ini tidak aktif atau tidak dijumpai.")
    if one("SELECT movement_id FROM stock_movements WHERE request_key=%s", (key,)):
        raise ValueError("Borang ini sudah diproses. Semak sejarah transaksi.")

    current = product["current_stock"]
    cost = product["unit_cost"]
    balance = current + quantity if incoming else current - quantity
    if balance < 0:
        raise ValueError(f"Stok tidak cukup. Baki tersedia {current} unit.")
    if balance > MAX_UNITS:
        raise ValueError("Jumlah melebihi had stok.")
    receipt = {}
    after = cost
    if incoming:
        if order and quantity > order["remaining"]:
            raise ValueError(f"Baki pesanan hanya {order['remaining']} unit.")
        receipt = read_receipt(order)
        costs = calculate_cost(current, cost, quantity, receipt["purchase_unit_cost"])
        after = costs["average"]
        movement = dict(product_id=product_id, quantity=quantity, reference_no=reference,
                        remarks=remarks, request_key=key, quote_id=order["quote_id"] if order else None,
                        **receipt)
        review = review_receipt(product, order, movement, costs)
        if review is not None:
            return review

    post_line(kind, product_id, quantity, reference, remarks, key, cost, after, balance,
              receipt, order["quote_id"] if order else None)
    label = "masuk" if incoming else "keluar"
    message = f"{product['sku']} · {quantity} unit {label}. Baki sekarang {balance} unit."
    if order:
        remaining = order["remaining"] - quantity
        status = "PARTIAL" if remaining else "COMPLETED"
        write("""UPDATE quotations SET received_qty=received_qty+%s,status=%s,revision=revision+1
                 WHERE quote_id=%s""", (quantity, status, order["quote_id"]))
        message += f" Baki pesanan {remaining} unit." if remaining else " Pesanan selesai."
    connection().commit()
    flash(message, "success")
    return redirect(url_for("reports.history"))


@inventory.route("/stok-masuk", defaults={"kind": "IN"}, methods=["GET", "POST"])
@inventory.route("/stok-keluar", defaults={"kind": "OUT"}, methods=["GET", "POST"])
@roles_required("ADMIN", "STAFF")
def movement(kind):
    incoming = kind == "IN"
    quote_id = query_id("quote_id") if incoming else None
    if incoming and not quote_id:
        if request.method == "POST":
            abort(409)
        return order_list(inbox=True)
    order = order_for_receipt(quote_id, lock=request.method == "POST")
    selected = order["product_id"] if order else query_id("product_id")
    error = None
    key = request.form.get("request_key", "")
    if request.method == "POST":
        if not re.fullmatch("[a-f0-9]{32}", key):
            abort(400)
        if not order:
            selected = request.form.get("product_id", type=int)
        try:
            if not incoming or request.form.get("action") != "edit":
                return record_movement(kind, order, key)
        except ValueError as exc:
            connection().rollback()
            error = str(exc)
        except IntegrityError as exc:
            connection().rollback()
            if exc.errno != 1062:
                raise
            error = "Borang sudah diproses. Semak sejarah transaksi."
    products = rows("""SELECT product_id,sku,product_name,current_stock,reorder_level FROM products
                       WHERE is_active=1 ORDER BY sku""")
    return render_template("movement.html", kind=kind, products=products, order=order, today=today(),
                           selected=selected, key=key or uuid4().hex, error=error), 422 if error else 200
