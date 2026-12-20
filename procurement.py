"""Archive of single-item quotations created before purchase requests."""
from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from common import roles_required
from db import connection, one, rows, write

procurement = Blueprint("procurement", __name__, url_prefix="/quotations")
admin = roles_required("ADMIN")
STATES = {
    "DRAFT": "Draf",
    "SELECTED": "Vendor dipilih",
    "PENDING": "Menunggu barang",
    "PARTIAL": "Diterima sebahagian",
    "COMPLETED": "Selesai",
    "CANCELLED": "Dibatalkan",
}
RECEIVABLE = ("PENDING", "PARTIAL")
SUMMARY = """
    SELECT q.*, q.quantity-q.received_qty AS remaining, p.sku, p.product_name,
           s.name AS supplier, o.quotation_no, o.price, o.delivery_days
    FROM quotations q JOIN products p ON q.product_id=p.product_id
    LEFT JOIN quotation_offers o ON o.quote_id=q.quote_id AND o.supplier_id=q.selected_supplier_id
    LEFT JOIN suppliers s ON s.supplier_id=q.selected_supplier_id
"""


def pending_orders(product_id=None):
    sql = SUMMARY + " WHERE q.status IN ('PENDING','PARTIAL')"
    if product_id:
        sql += " AND q.product_id=%s"
    return rows(sql + " ORDER BY q.quote_id DESC", (product_id,) if product_id else ())


@procurement.get("/archive")
def index():
    status = request.args.get("status", "")
    if status and status not in STATES:
        abort(400)
    query = SUMMARY + " WHERE TRUE"
    if g.user["role"] == "STAFF":
        query += " AND q.status NOT IN ('DRAFT','SELECTED')"
    if status:
        query += " AND q.status=%s"
    quotes = rows(query + " ORDER BY q.quote_id DESC", (status,) if status else ())
    return render_template("quotes.html", quotes=quotes, states=STATES, status=status)


@procurement.get("/<int:quote_id>")
def detail(quote_id):
    quote = one(SUMMARY + " WHERE q.quote_id=%s", (quote_id,))
    if not quote:
        abort(404)
    staff = g.user["role"] == "STAFF"
    if staff and quote["status"] in ("DRAFT", "SELECTED"):
        abort(403)
    offers = [] if staff else rows("""
        SELECT o.*, s.name, s.is_active FROM quotation_offers o
        JOIN suppliers s ON o.supplier_id=s.supplier_id
        WHERE quote_id=%s ORDER BY o.price,o.delivery_days,s.name
    """, (quote_id,))
    receipts = rows("""
        SELECT m.*,u.name AS actor,m.quantity*m.purchase_unit_cost AS subtotal
        FROM stock_movements m JOIN users u ON u.user_id=m.user_id
        WHERE m.quote_id=%s ORDER BY m.movement_id DESC
    """, (quote_id,))
    return render_template("quote_detail.html", q=quote, offers=offers, receipts=receipts, states=STATES)


@procurement.get("/new")
@admin
def draft():
    return redirect(url_for("purchasing.index_quotes", status="QUOTING"))


@procurement.post("/<int:quote_id>")
@admin
def change(quote_id):
    if request.form.get("action") != "cancel":
        abort(409)
    q = one("SELECT * FROM quotations WHERE quote_id=%s FOR UPDATE", (quote_id,))
    if not q:
        abort(404)
    if str(q["revision"]) != request.form.get("revision") or q["status"] in ("CANCELLED", "COMPLETED"):
        abort(409)
    write("UPDATE quotations SET status='CANCELLED',revision=revision+1 WHERE quote_id=%s", (quote_id,))
    connection().commit()
    return redirect(url_for("procurement.detail", quote_id=quote_id))
