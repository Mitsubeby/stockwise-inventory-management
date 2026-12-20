"""Purchase requests, vendor comparisons and the two Manager decisions."""
import re
from decimal import Decimal
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from mysql.connector import IntegrityError

from common import Pagination, field, integer, price_field, query_id, roles_required
from db import connection, one, rows, write
from procurement import pending_orders

purchasing = Blueprint("purchasing", __name__)
STAGES = {
    "SUBMITTED": "Semakan PR",
    "RETURNED": "Perlu pindaan",
    "QUOTING": "Sebut harga",
    "REVIEW": "Semakan vendor",
    "ORDERED": "Menunggu barang",
    "PARTIAL": "Diterima sebahagian",
    "COMPLETED": "Selesai",
    "REJECTED": "Ditolak",
}
ISSUED = ("ORDERED", "PARTIAL", "COMPLETED")
PR_QUERY = """
    SELECT r.*,u.name AS requester FROM purchase_requests r
    JOIN users u ON u.user_id=r.requested_by
"""
DEMO = {
    "NET-001": (30, "11.80", "12.50"),
    "IT-001": (10, "22.00", "20.00"),
    "OFF-001": (5, "15.00", "16.00"),
}


def event(pr_id, action, note=""):
    write("""INSERT INTO purchase_events(pr_id,actor_id,actor_role,action,note)
             VALUES (%s,%s,%s,%s,%s)""",
          (pr_id, g.user["user_id"], g.user["role"], action, note))


def get_pr(pr_id, *, lock=False):
    pr = one(PR_QUERY + " WHERE r.pr_id=%s" + (" FOR UPDATE OF r" if lock else ""), (pr_id,))
    if not pr:
        abort(404)
    if g.user["role"] == "STAFF" and pr["requested_by"] != g.user["user_id"]:
        abort(403)
    return pr


def check_revision(pr, *stages):
    if pr["stage"] not in stages or str(pr["revision"]) != request.form.get("revision"):
        abort(409)


def pr_url(pr_id):
    return url_for("purchasing.detail", pr_id=pr_id)


def request_key():
    key = request.form.get("request_key", "")
    if not re.fullmatch("[0-9a-f]{32}", key):
        abort(400)
    return key


def items_for(pr_id, lock=False):
    return rows("""
        SELECT i.*,p.sku,p.product_name,p.current_stock,p.is_active
        FROM request_items i JOIN products p ON i.product_id=p.product_id
        WHERE i.pr_id=%s ORDER BY p.sku
    """ + (" FOR SHARE OF p" if lock else ""), (pr_id,))


def purchase_tasks():
    role = g.user["role"]
    if role == "STAFF":
        return one("""SELECT COUNT(*) AS n FROM purchase_requests
                      WHERE requested_by=%s AND stage='RETURNED'""", (g.user["user_id"],))["n"]
    condition = "stage='QUOTING'" if role == "ADMIN" else "stage IN ('SUBMITTED','REVIEW')"
    return one("SELECT COUNT(*) AS n FROM purchase_requests WHERE " + condition)["n"]


@purchasing.get("/requests", endpoint="index_requests")
@purchasing.get("/quotations", endpoint="index_quotes")
def index():
    quotes = request.endpoint == "purchasing.index_quotes"
    role = g.user["role"]
    if quotes and role == "STAFF":
        return redirect(url_for("purchasing.index_requests"))
    status = request.args.get("status", "")
    q = request.args.get("q", "").strip()
    stages = {k: v for k, v in STAGES.items() if not quotes or k in ("QUOTING", "REVIEW", *ISSUED)}
    if status and status not in stages:
        abort(400)
    conditions, values = ["TRUE"], []
    if role == "STAFF":
        conditions.append("r.requested_by=%s")
        values.append(g.user["user_id"])
    if quotes:
        conditions.append("r.stage IN ('QUOTING','REVIEW','ORDERED','PARTIAL','COMPLETED')")
    if status:
        conditions.append("r.stage=%s")
        values.append(status)
    if q:
        conditions.append("""(LOCATE(%s,CONCAT('PR-',r.pr_id)) OR LOCATE(%s,r.purpose) OR
            EXISTS (SELECT 1 FROM request_items a JOIN products p ON a.product_id=p.product_id
                    WHERE a.pr_id=r.pr_id AND (LOCATE(%s,p.sku) OR LOCATE(%s,p.product_name))))""")
        values.extend([q] * 4)
    scope = " FROM purchase_requests r WHERE " + " AND ".join(conditions)
    pager = Pagination(one("SELECT COUNT(*) AS n" + scope, values)["n"])
    priority = {"STAFF": "r.stage='RETURNED'", "ADMIN": "r.stage='QUOTING'",
                "MANAGER": "r.stage IN ('SUBMITTED','REVIEW')"}[role]
    listing = rows("""
        SELECT r.*, (SELECT name FROM users WHERE user_id=r.requested_by) AS requester,
          (SELECT COUNT(*) FROM request_items WHERE pr_id=r.pr_id) AS line_count
    """ + scope + " ORDER BY (" + priority + ") DESC,r.pr_id DESC LIMIT %s OFFSET %s",
        [*values, pager.size, pager.offset])
    return render_template("buy/requests.html", listing=listing, pager=pager, stages=stages,
                           quotes=quotes, status=status, q=q)


@purchasing.route("/requests/new", methods=["GET", "POST"])
@purchasing.route("/requests/<int:pr_id>/edit", methods=["GET", "POST"])
@roles_required("STAFF")
def create(pr_id=None):
    post = request.method == "POST"
    pr = get_pr(pr_id, lock=post) if pr_id is not None else {}
    if pr:
        if post:
            check_revision(pr, "RETURNED")
        elif pr["stage"] != "RETURNED":
            return redirect(pr_url(pr_id))
    products = rows("""SELECT product_id,sku,product_name,current_stock FROM products
                       WHERE is_active=1 ORDER BY sku""" + (" FOR SHARE" if post else ""))
    values = dict(pr)
    key = request_key() if post else uuid4().hex
    error = None
    if pr:
        values.update({f"qty_{i['product_id']}": i["quantity"] for i in items_for(pr_id)})
    elif current_app.config["MODE"] == "demo" and request.args.get("example") == "1":
        values.update(purpose="Bekalan operasi bulan hadapan", estimate="700.00")
        for p in products:
            if p["sku"] in DEMO:
                values[f"qty_{p['product_id']}"] = DEMO[p["sku"]][0]
    if post:
        values = request.form
        try:
            purpose = field("purpose", "tujuan pembelian", 255)
            estimate = price_field("estimate", "anggaran kos")
            requested = []
            valid_keys = {f"qty_{p['product_id']}" for p in products}
            for name, value in values.items():
                if name.startswith("qty_") and value and name not in valid_keys:
                    raise ValueError("Produk sudah berubah. Muat semula senarai produk.")
            for p in products:
                name = f"qty_{p['product_id']}"
                if values.get(name, "").strip():
                    requested.append((p, integer(name, p["sku"])))
            if not requested:
                raise ValueError("Isi kuantiti untuk sekurang-kurangnya satu produk.")
            if pr:
                write("""UPDATE purchase_requests SET purpose=%s,estimate=%s,stage='SUBMITTED',
                         revision=revision+1 WHERE pr_id=%s""", (purpose, estimate, pr_id))
                write("DELETE FROM request_items WHERE pr_id=%s", (pr_id,))
            else:
                pr_id = write("""INSERT INTO purchase_requests
                    (requested_by,purpose,estimate,stage,request_key) VALUES (%s,%s,%s,'SUBMITTED',%s)""",
                    (g.user["user_id"], purpose, estimate, key))
            for p, qty in requested:
                write("INSERT INTO request_items(pr_id,product_id,quantity) VALUES (%s,%s,%s)",
                      (pr_id, p["product_id"], qty))
            lines = ", ".join(f"{p['sku']} × {qty}" for p, qty in requested)
            event(pr_id, "PR dihantar semula" if pr else "PR dihantar", f"{purpose} · RM{estimate:.2f} · {lines}")
            connection().commit()
            return redirect(pr_url(pr_id))
        except IntegrityError as exc:
            connection().rollback()
            if exc.errno != 1062:
                raise
            saved = one("SELECT pr_id FROM purchase_requests WHERE request_key=%s AND requested_by=%s",
                        (key, g.user["user_id"]))
            if saved:
                return redirect(pr_url(saved["pr_id"]))
            abort(409)
        except ValueError as exc:
            connection().rollback()
            error = str(exc)
    return render_template("buy/request_form.html", products=products, values=values, key=key,
                           pr=pr, error=error), 422 if error else 200


def offers_for(pr_id, items, lock=False):
    offers = rows("""
        SELECT v.*,s.name,s.is_active FROM vendor_quotes v
        JOIN suppliers s ON v.supplier_id=s.supplier_id WHERE v.pr_id=%s ORDER BY s.name
    """ + (" FOR SHARE OF s" if lock else ""), (pr_id,))
    by_id = {v["supplier_id"]: v for v in offers}
    for offer in offers:
        offer["prices"] = {}
    for line in rows("SELECT * FROM vendor_prices WHERE pr_id=%s", (pr_id,)):
        by_id[line["supplier_id"]]["prices"][line["product_id"]] = line["price"]
    for offer in offers:
        prices = offer["prices"]
        offer["complete"] = len(prices) == len(items)
        offer["total"] = sum(i["quantity"] * prices.get(i["product_id"], 0) for i in items)
    for item in items:
        available = [v for v in offers if v["is_active"] and item["product_id"] in v["prices"]]
        if available:
            best = min(available, key=lambda v: (v["prices"][item["product_id"]], v["delivery_days"]))
            item["best"] = best["supplier_id"]
    return by_id


def selection(items, vendors, *, posted=False):
    groups = {}
    for item in items:
        pid = item["product_id"]
        sid = integer(f"vendor_{pid}", item["sku"]) if posted else item["selected_supplier_id"]
        vendor = vendors.get(sid)
        if not vendor or pid not in vendor["prices"]:
            raise ValueError(f"Pilih tawaran yang sah untuk {item['sku']}.")
        price = vendor["prices"][pid]
        group = groups.setdefault(sid, dict(vendor=vendor, lines=[], total=Decimal(0)))
        group["lines"].append((item, price))
        group["total"] += item["quantity"] * price
    return groups


def purchase_costs(pr_id):
    """Committed cost across all POs in a PR, including partial deliveries."""
    actual = one("""
        SELECT COALESCE(SUM(m.quantity*m.purchase_unit_cost),0) AS total
        FROM purchase_orders o JOIN goods_receipts g ON o.po_id=g.po_id
        JOIN receipt_movements x ON x.grn_id=g.grn_id
        JOIN stock_movements m ON m.movement_id=x.movement_id WHERE o.pr_id=%s
    """, (pr_id,))["total"]
    pending = one("""
        SELECT COALESCE(SUM((i.quantity-i.received_qty)*i.price),0) AS total
        FROM purchase_orders o JOIN order_items i ON o.po_id=i.po_id WHERE o.pr_id=%s
    """, (pr_id,))["total"]
    return dict(actual=actual, pending=pending, total=actual + pending)


@purchasing.get("/requests/<int:pr_id>")
def detail(pr_id):
    pr = get_pr(pr_id)
    items = items_for(pr_id)
    staff = g.user["role"] == "STAFF"
    vendors = {} if staff else offers_for(pr_id, items)
    single = min((v["total"] for v in vendors.values() if v["complete"] and v["is_active"]), default=None)
    groups = {}
    if not staff and pr["stage"] in ("REVIEW", *ISSUED):
        groups = selection(items, vendors)
    suppliers = []
    if pr["stage"] == "QUOTING" and g.user["role"] == "ADMIN":
        suppliers = rows("""SELECT supplier_id,name FROM suppliers s WHERE is_active AND NOT EXISTS
                           (SELECT 1 FROM vendor_quotes v WHERE v.pr_id=%s AND v.supplier_id=s.supplier_id)
                           ORDER BY name""", (pr_id,))
    events = rows("""SELECT e.*,u.name FROM purchase_events e JOIN users u ON e.actor_id=u.user_id
                     WHERE e.pr_id=%s ORDER BY e.event_id DESC""", (pr_id,))
    orders = rows("""SELECT o.*,SUM(i.quantity) AS qty,SUM(i.received_qty) AS received,
                    SUM(i.price*i.quantity) AS total FROM purchase_orders o
                    JOIN order_items i ON o.po_id=i.po_id WHERE pr_id=%s
                    GROUP BY o.po_id ORDER BY o.po_id""", (pr_id,))
    return render_template("buy/detail.html", pr=pr, lines=items, vendors=vendors, suppliers=suppliers,
                           events=events, orders=orders, groups=groups, stages=STAGES,
                           single=single, costs=purchase_costs(pr_id) if orders else None,
                           total=sum(group["total"] for group in groups.values()))


@purchasing.route("/requests/<int:pr_id>/quotation/<int:sid>", methods=["GET", "POST"])
@roles_required("ADMIN")
def quote(pr_id, sid):
    post = request.method == "POST"
    pr = get_pr(pr_id, lock=post)
    if post:
        check_revision(pr, "QUOTING")
    elif pr["stage"] != "QUOTING":
        return redirect(pr_url(pr_id))
    vendor = one("SELECT * FROM suppliers WHERE supplier_id=%s AND is_active" +
                 (" FOR SHARE" if post else ""), (sid,))
    if not vendor:
        abort(404)
    items = items_for(pr_id)
    offer = offers_for(pr_id, items).get(sid)
    values = dict(offer or {})
    if offer:
        values.update({f"price_{pid}": price for pid, price in offer["prices"].items()})
    if current_app.config["MODE"] == "demo" and not offer and request.args.get("example") == "1":
        col = 1 if vendor["name"] == "Rangkaian Maju" else 2
        values.update(quotation_no=f"QT-{pr_id}-{sid}", delivery_days=4-col)
        for item in items:
            if item["sku"] in DEMO:
                values[f"price_{item['product_id']}"] = DEMO[item["sku"]][col]
    error = None
    if post:
        values = request.form
        try:
            number = field("quotation_no", "nombor sebut harga", 50)
            days = integer("delivery_days", "Tempoh penghantaran", 0)
            prices = {}
            for item in items:
                pid = item["product_id"]
                if values.get(f"price_{pid}", "").strip():
                    prices[pid] = price_field(f"price_{pid}", f"harga {item['sku']}")
            if not prices:
                raise ValueError("Masukkan sekurang-kurangnya satu harga seunit.")
            if offer:
                write("""UPDATE vendor_quotes SET quotation_no=%s,delivery_days=%s,recorded_by=%s
                         WHERE pr_id=%s AND supplier_id=%s""", (number, days, g.user["user_id"], pr_id, sid))
                write("DELETE FROM vendor_prices WHERE pr_id=%s AND supplier_id=%s", (pr_id, sid))
            else:
                write("""INSERT INTO vendor_quotes(pr_id,supplier_id,quotation_no,delivery_days,recorded_by)
                         VALUES (%s,%s,%s,%s,%s)""", (pr_id, sid, number, days, g.user["user_id"]))
            for pid, price in prices.items():
                write("""INSERT INTO vendor_prices(pr_id,supplier_id,product_id,price)
                         VALUES (%s,%s,%s,%s)""", (pr_id, sid, pid, price))
            write("UPDATE purchase_requests SET revision=revision+1 WHERE pr_id=%s", (pr_id,))
            snapshot = ", ".join(f"{i['sku']} RM{prices[i['product_id']]:.2f}"
                                 for i in items if i["product_id"] in prices)
            event(pr_id, "Quotation dikemas kini" if offer else "Quotation direkod",
                  f"{vendor['name']} · {number} · {days} hari · {snapshot}")
            connection().commit()
            return redirect(pr_url(pr_id))
        except ValueError as exc:
            connection().rollback()
            error = str(exc)
    return render_template("buy/quote.html", pr=pr, vendor=vendor, lines=items, values=values,
                           offer=offer, error=error), 422 if error else 200


def issue_orders(pr_id, groups):
    for sid, group in groups.items():
        po_id = write("""INSERT INTO purchase_orders(pr_id,supplier_id,supplier_name)
                         VALUES (%s,%s,%s)""", (pr_id, sid, group["vendor"]["name"]))
        for item, price in group["lines"]:
            write("""INSERT INTO order_items(po_id,product_id,product_name,quantity,price)
                     VALUES (%s,%s,%s,%s,%s)""",
                  (po_id, item["product_id"], item["product_name"], item["quantity"], price))
        event(pr_id, f"PO-{po_id} dijana", f"{group['vendor']['name']} · RM{group['total']:.2f}")


@purchasing.post("/requests/<int:pr_id>/propose")
@roles_required("ADMIN")
def propose(pr_id):
    pr = get_pr(pr_id, lock=True)
    check_revision(pr, "QUOTING")
    try:
        items = items_for(pr_id, lock=True)
        vendors = offers_for(pr_id, items, lock=True)
        groups = selection(items, vendors, posted=True)
        if any(not i["is_active"] for i in items) or any(not v["vendor"]["is_active"] for v in groups.values()):
            raise ValueError("Semak produk dan pembekal yang tidak aktif.")
        total = sum(group["total"] for group in groups.values())
        if total > Decimal("9999999999.99"):
            raise ValueError("Jumlah melebihi had bajet sistem.")
        note = field("note", "catatan", 255, False)
        decisions = []
        for sid, group in groups.items():
            codes = []
            for item, price in group["lines"]:
                write("UPDATE request_items SET selected_supplier_id=%s WHERE pr_id=%s AND product_id=%s",
                      (sid, pr_id, item["product_id"]))
                codes.append(f"{item['sku']} @ RM{price:.2f}")
            decisions.append(group["vendor"]["name"] + " · " + ", ".join(codes))
        write("""UPDATE purchase_requests SET stage='REVIEW',proposed_by=%s,revision=revision+1
                 WHERE pr_id=%s""", (g.user["user_id"], pr_id))
        event(pr_id, "Pilihan vendor dihantar", " · ".join([f"RM{total:.2f}", *decisions, note]).rstrip(" ·"))
        connection().commit()
    except ValueError as exc:
        connection().rollback()
        flash(str(exc), "error")
    return redirect(pr_url(pr_id))


def decide(pr, action, note):
    pr_id = pr["pr_id"]
    manager = g.user["user_id"]
    first = pr["stage"] == "SUBMITTED"
    if manager in (pr["requested_by"], pr["proposed_by"]):
        abort(403)
    if action in ("return", "reject"):
        if not note:
            raise ValueError("Berikan sebab untuk memulangkan atau menolak permohonan.")
        stage = "REJECTED" if action == "reject" else ("RETURNED" if first else "QUOTING")
        label = "PR" if first else "Pilihan vendor"
        write("UPDATE purchase_requests SET stage=%s,revision=revision+1 WHERE pr_id=%s", (stage, pr_id))
        event(pr_id, label + (" ditolak" if action == "reject" else " dipulangkan"), note)
        return
    if action != "approve":
        abort(400)
    items = items_for(pr_id, lock=True)
    if not items or any(not i["is_active"] for i in items):
        raise ValueError("Semak produk yang tidak aktif sebelum meluluskan PR.")
    if first:
        budget = price_field("budget", "had bajet")
        write("""UPDATE purchase_requests SET first_approver=%s,budget=%s,stage='QUOTING',
                 revision=revision+1 WHERE pr_id=%s""", (manager, budget, pr_id))
        event(pr_id, "Kelulusan 1 · PR diluluskan", f"Had RM{budget:.2f} · {note}".rstrip(" ·"))
        return
    if not pr["first_approver"] or not pr["proposed_by"]:
        abort(409)
    groups = selection(items, offers_for(pr_id, items, lock=True))
    for group in groups.values():
        if not group["vendor"]["is_active"]:
            raise ValueError("Pembekal tidak aktif. Pulangkan pilihan kepada Admin.")
        if group["vendor"]["recorded_by"] == manager:
            abort(403)
    total = sum(group["total"] for group in groups.values())
    if total > pr["budget"]:
        if request.form.get("increase") != "yes" or not note:
            raise ValueError("Sahkan kenaikan bajet dan isi sebab sebelum meluluskan pilihan vendor.")
        event(pr_id, "Tambahan bajet diluluskan", f"RM{pr['budget']:.2f} → RM{total:.2f} · {note}")
    write("""UPDATE purchase_requests SET final_approver=%s,stage='ORDERED',
             budget=GREATEST(budget,%s),revision=revision+1 WHERE pr_id=%s""", (manager, total, pr_id))
    event(pr_id, "Kelulusan 2 · Vendor diluluskan", f"RM{total:.2f} · {note}".rstrip(" ·"))
    issue_orders(pr_id, groups)


@purchasing.post("/requests/<int:pr_id>/decision")
@roles_required("MANAGER")
def decision(pr_id):
    pr = get_pr(pr_id, lock=True)
    check_revision(pr, "SUBMITTED", "REVIEW")
    try:
        decide(pr, request.form.get("action"), field("note", "catatan", 255, False))
        connection().commit()
    except ValueError as exc:
        connection().rollback()
        flash(str(exc), "error")
    return redirect(pr_url(pr_id))


@purchasing.post("/requests/<int:pr_id>/budget")
@roles_required("MANAGER")
def increase_budget(pr_id):
    pr = get_pr(pr_id, lock=True)
    check_revision(pr, "ORDERED", "PARTIAL")
    if g.user["user_id"] in (pr["requested_by"], pr["proposed_by"]):
        abort(403)
    try:
        amount = price_field("budget", "had bajet baharu")
        reason = field("note", "sebab tambahan bajet", 255)
        if amount <= pr["budget"]:
            raise ValueError("Had baharu perlu melebihi had semasa.")
        write("UPDATE purchase_requests SET budget=%s,revision=revision+1 WHERE pr_id=%s", (amount, pr_id))
        event(pr_id, "Tambahan bajet invois", f"RM{pr['budget']:.2f} → RM{amount:.2f} · {reason}")
        connection().commit()
    except ValueError as exc:
        connection().rollback()
        flash(str(exc), "error")
    return redirect(pr_url(pr_id))


@purchasing.get("/orders")
def orders():
    return order_list()


def order_list(inbox=False):
    q = request.args.get("q", "").strip()
    product = query_id("product_id")
    status = "open" if inbox else request.args.get("status", "")
    if status not in ("", "open", "partial", "complete"):
        abort(400)
    filters = ["TRUE"]
    params = []
    if q:
        filters.append("""(LOCATE(%s,o.supplier_name) OR LOCATE(%s,CONCAT('PO-',o.po_id)) OR
                           LOCATE(%s,CONCAT('PR-',o.pr_id)) OR LOCATE(%s,v.quotation_no))""")
        params.extend([q]*4)
    if product:
        filters.append("EXISTS (SELECT 1 FROM order_items x WHERE x.po_id=o.po_id AND x.product_id=%s AND x.received_qty<x.quantity)")
        params.append(product)
    scope = """
        FROM purchase_orders o
        JOIN vendor_quotes v ON v.pr_id=o.pr_id AND v.supplier_id=o.supplier_id
        JOIN (SELECT po_id, SUM(quantity) AS qty, SUM(received_qty) AS received,
              SUM(quantity*price) AS total FROM order_items GROUP BY po_id) i ON i.po_id=o.po_id
        WHERE
    """
    if status == "open":
        filters.append("i.received<i.qty")
    elif status == "partial":
        filters.append("i.received>0 AND i.received<i.qty")
    elif status == "complete":
        filters.append("i.received=i.qty")
    scope += " AND ".join(filters)
    pager = Pagination(one("SELECT COUNT(*) AS n" + scope, params)["n"])
    listing = rows("""SELECT o.*,v.quotation_no,i.qty,i.received,i.total""" + scope +
                   " ORDER BY o.po_id DESC LIMIT %s OFFSET %s", [*params, pager.size, pager.offset])
    selected = one("SELECT sku FROM products WHERE product_id=%s", (product,)) if product else None
    legacy = pending_orders(product) if inbox and not q else []
    return render_template("buy/orders.html", orders=listing, legacy=legacy, inbox=inbox, status=status,
                           q=q, product=product, selected=selected, pager=pager)


def order_info(po_id, lock=False):
    # A locking read avoids opening an older consistent snapshot while another GRN commits.
    order = one("""
        SELECT o.*,v.quotation_no,v.delivery_days,s.is_active
        FROM purchase_orders o JOIN vendor_quotes v ON v.pr_id=o.pr_id AND v.supplier_id=o.supplier_id
        JOIN suppliers s ON s.supplier_id=o.supplier_id WHERE o.po_id=%s
    """ + (" FOR SHARE" if lock else ""), (po_id,))
    if not order:
        abort(404)
    pr = one("SELECT * FROM purchase_requests WHERE pr_id=%s" + (" FOR UPDATE" if lock else ""),
             (order["pr_id"],))
    if not pr["first_approver"] or not pr["final_approver"] or pr["stage"] not in ISSUED:
        abort(409)
    lines = rows("""
        SELECT i.*,i.quantity-i.received_qty AS remaining,p.sku,p.current_stock,p.unit_cost,p.is_active
        FROM order_items i JOIN products p ON i.product_id=p.product_id
        WHERE i.po_id=%s ORDER BY i.product_id
    """ + (" FOR UPDATE" if lock else ""), (po_id,))
    order["total"] = sum(i["quantity"] * i["price"] for i in lines)
    order["qty"] = sum(i["quantity"] for i in lines)
    order["received"] = sum(i["received_qty"] for i in lines)
    return order, pr, lines


@purchasing.get("/orders/<int:po_id>")
def order(po_id):
    po, pr, lines = order_info(po_id)
    receipts = rows("""
        SELECT a.*,u.name AS actor,m.quantity,m.purchase_unit_cost,m.wac_before,m.wac_after,
               m.quantity*m.purchase_unit_cost AS subtotal,
               m.balance_after,p.sku,i.product_name
        FROM goods_receipts a JOIN users u ON u.user_id=a.received_by
        JOIN receipt_movements b ON a.grn_id=b.grn_id
        JOIN stock_movements m ON b.movement_id=m.movement_id
        JOIN products p ON p.product_id=m.product_id
        JOIN order_items i ON i.po_id=a.po_id AND i.product_id=m.product_id
        WHERE a.po_id=%s ORDER BY a.grn_id DESC,p.sku
    """, (po_id,))
    approver = one("SELECT name FROM users WHERE user_id=%s", (pr["final_approver"],))
    invoiced = sum(r["subtotal"] for r in receipts)
    return render_template("buy/order.html", po=po, pr=pr, lines=lines, receipts=receipts,
                           invoiced=invoiced, approver=approver["name"])
