"""Physical counts and manager-approved inventory adjustments."""
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from itsdangerous import BadData, URLSafeSerializer
from mysql.connector import IntegrityError

from common import Pagination, field, integer, price_field, roles_required
from db import connection, one, rows, write
from inventory import post_line
from purchasing import request_key

adjustments = Blueprint("adjustments", __name__, url_prefix="/adjustments")
LABELS = {"SUBMITTED": "Menunggu Manager", "RETURNED": "Perlu kira semula",
          "APPROVED": "Diluluskan", "REJECTED": "Ditolak", "MATCHED": "Kiraan sepadan"}


def event(count_id, action, note=""):
    write("INSERT INTO stock_count_events(count_id,actor_id,action,note) VALUES (%s,%s,%s,%s)",
          (count_id, g.user["user_id"], action, note))


def count_record(count_id, lock=False):
    record = one("""SELECT c.*,u.name AS requester FROM stock_counts c
                    JOIN users u ON u.user_id=c.requested_by WHERE c.count_id=%s""" +
                 (" FOR UPDATE OF c" if lock else ""), (count_id,))
    if not record:
        abort(404)
    if g.user["role"] == "STAFF" and record["requested_by"] != g.user["user_id"]:
        abort(403)
    return record


def products(lock=False):
    return rows("""SELECT p.product_id,p.sku,p.product_name,p.current_stock,p.unit_cost,
                   COALESCE((SELECT MAX(m.movement_id) FROM stock_movements m
                             WHERE m.product_id=p.product_id),0) AS last_movement
                   FROM products p WHERE p.is_active=1 ORDER BY p.product_id""" +
                (" FOR UPDATE OF p" if lock else ""))


def snapshot(item):
    return [item["product_id"], item["current_stock"], item["last_movement"]]


def latest_movement(product_id):
    movement = one("""SELECT movement_id FROM stock_movements WHERE product_id=%s
                      ORDER BY movement_id DESC LIMIT 1 FOR SHARE""", (product_id,))
    return movement["movement_id"] if movement else 0


@adjustments.get("")
def index():
    params = []
    where = ""
    if g.user["role"] == "STAFF":
        where = " WHERE c.requested_by=%s"
        params.append(g.user["user_id"])
    scope = " FROM stock_counts c JOIN users u ON u.user_id=c.requested_by" + where
    pager = Pagination(one("SELECT COUNT(*) AS n" + scope, params)["n"])
    listing = rows("SELECT c.*,u.name AS requester" + scope +
                   " ORDER BY c.count_id DESC LIMIT %s OFFSET %s", [*params, pager.size, pager.offset])
    return render_template("adjustments/list.html", listing=listing, labels=LABELS, pager=pager)


@adjustments.route("/new", methods=["GET", "POST"])
@adjustments.route("/<int:count_id>/edit", methods=["GET", "POST"])
@roles_required("STAFF")
def create(count_id=None):
    is_post = request.method == "POST"
    record = count_record(count_id, lock=is_post) if count_id else None
    if record and (record["status"] != "RETURNED" or
                   (is_post and str(record["revision"]) != request.form.get("revision"))):
        abort(409)
    items = products(lock=is_post)
    if is_post:
        for item in items:
            item["last_movement"] = latest_movement(item["product_id"])
    signer = URLSafeSerializer(current_app.secret_key, salt="physical-stock-count")
    key = request_key() if is_post else uuid4().hex
    values = request.form if is_post else {}
    error = None
    if is_post:
        try:
            selected = []
            valid = {f"qty_{p['product_id']}" for p in items}
            if any(k.startswith("qty_") and k not in valid and v.strip() for k, v in request.form.items()):
                raise ValueError("Produk sudah berubah. Muat semula dan buat kiraan semula.")
            for item in items:
                pid = item["product_id"]
                if not request.form.get(f"qty_{pid}", "").strip():
                    continue
                qty = integer(f"qty_{pid}", item["sku"], 0)
                try:
                    old = signer.loads(request.form.get(f"snapshot_{pid}", ""))
                except BadData:
                    raise ValueError("Maklumat kiraan tidak sah. Muat semula dan kira semula.") from None
                if old != snapshot(item):
                    raise ValueError(f"Stok {item['sku']} berubah sejak borang dibuka. Muat semula dan kira semula.")
                reason = field(f"reason_{pid}", f"sebab {item['sku']}", 255,
                               required=qty != item["current_stock"])
                selected.append((item, qty, reason))
            if not selected:
                raise ValueError("Isi kiraan fizikal untuk sekurang-kurangnya satu produk.")
            status = "SUBMITTED" if any(q != p["current_stock"] for p, q, _ in selected) else "MATCHED"
            if record:
                write("DELETE FROM stock_count_items WHERE count_id=%s", (count_id,))
                write("UPDATE stock_counts SET status=%s,revision=revision+1 WHERE count_id=%s",
                      (status, count_id))
            else:
                count_id = write("""INSERT INTO stock_counts(requested_by,status,request_key)
                                    VALUES (%s,%s,%s)""", (g.user["user_id"], status, key))
            for item, qty, reason in selected:
                write("""INSERT INTO stock_count_items
                         (count_id,product_id,system_qty,counted_qty,last_movement,reason)
                         VALUES (%s,%s,%s,%s,%s,%s)""",
                      (count_id, item["product_id"], item["current_stock"], qty,
                       item["last_movement"], reason))
                event(count_id, "Butiran kiraan", f"{item['sku']} · Sistem {item['current_stock']} · Fizikal {qty} · {reason}")
            event(count_id, "Kiraan dihantar" if status == "SUBMITTED" else "Kiraan sepadan")
            connection().commit()
            return redirect(url_for("adjustments.detail", count_id=count_id))
        except IntegrityError as exc:
            connection().rollback()
            if exc.errno != 1062:
                raise
            saved = one("SELECT count_id FROM stock_counts WHERE request_key=%s AND requested_by=%s",
                        (key, g.user["user_id"]))
            if saved:
                return redirect(url_for("adjustments.detail", count_id=saved["count_id"]))
            abort(409)
        except ValueError as exc:
            connection().rollback()
            error = str(exc)
    tokens = {p["product_id"]: (request.form.get(f"snapshot_{p['product_id']}", "")
                                if is_post else signer.dumps(snapshot(p))) for p in items}
    return render_template("adjustments/form.html", items=items, record=record, key=key,
                           values=values, tokens=tokens, error=error), 422 if error else 200


@adjustments.get("/<int:count_id>")
def detail(count_id):
    record = count_record(count_id)
    items = rows("""SELECT i.*,p.sku,p.product_name,p.current_stock,
                    COALESCE(posted.wac_before,p.unit_cost) AS unit_cost,p.is_active,
                    COALESCE((SELECT MAX(m.movement_id) FROM stock_movements m
                              WHERE m.product_id=p.product_id),0) AS current_movement
                    FROM stock_count_items i JOIN products p ON p.product_id=i.product_id
                    LEFT JOIN stock_movements posted ON posted.movement_id=i.movement_id
                    WHERE i.count_id=%s ORDER BY p.sku""", (count_id,))
    events = rows("""SELECT e.*,u.name FROM stock_count_events e JOIN users u ON u.user_id=e.actor_id
                     WHERE e.count_id=%s ORDER BY e.event_id DESC""", (count_id,))
    return render_template("adjustments/detail.html", record=record, items=items, events=events, labels=LABELS)


@adjustments.post("/<int:count_id>/decision")
@roles_required("MANAGER")
def decision(count_id):
    record = count_record(count_id, lock=True)
    if record["status"] != "SUBMITTED" or str(record["revision"]) != request.form.get("revision"):
        abort(409)
    if record["requested_by"] == g.user["user_id"]:
        abort(403)
    action = request.form.get("action")
    if action not in ("approve", "return", "reject"):
        abort(400)
    try:
        note = field("note", "sebab keputusan", 255, required=action != "approve")
        if action == "approve":
            items = rows("""SELECT i.*,p.sku,p.current_stock,p.unit_cost,p.is_active,
                            COALESCE((SELECT MAX(m.movement_id) FROM stock_movements m
                                      WHERE m.product_id=p.product_id),0) AS current_movement
                            FROM stock_count_items i JOIN products p ON p.product_id=i.product_id
                            WHERE i.count_id=%s ORDER BY i.product_id FOR UPDATE OF p""", (count_id,))
            for item in items:
                item["current_movement"] = latest_movement(item["product_id"])
                if not item["is_active"] or item["current_stock"] != item["system_qty"] or item["current_movement"] != item["last_movement"]:
                    raise ValueError(f"Stok {item['sku']} berubah sejak kiraan. Pulangkan kepada Staff untuk kira semula.")
                item["approved_cost"] = item["unit_cost"]
                if item["counted_qty"] > item["system_qty"] and item["unit_cost"] == 0:
                    item["approved_cost"] = price_field(f"cost_{item['product_id']}", f"kos disemak {item['sku']}")
            for item in items:
                delta = item["counted_qty"] - item["system_qty"]
                if delta:
                    mid = post_line("IN" if delta > 0 else "OUT", item["product_id"], abs(delta),
                                    f"ADJ-{count_id}", item["reason"], uuid4().hex, item["unit_cost"],
                                    item["approved_cost"], item["counted_qty"], {})
                    write("UPDATE stock_count_items SET movement_id=%s WHERE count_id=%s AND product_id=%s",
                          (mid, count_id, item["product_id"]))
            status, label = "APPROVED", "Diluluskan"
        elif action == "return":
            status, label = "RETURNED", "Dipulangkan untuk kira semula"
        else:
            status, label = "REJECTED", "Ditolak"
        write("UPDATE stock_counts SET status=%s,revision=revision+1 WHERE count_id=%s", (status, count_id))
        event(count_id, label, note)
        connection().commit()
        flash(label + ".", "success")
    except ValueError as exc:
        connection().rollback()
        flash(str(exc), "error")
    return redirect(url_for("adjustments.detail", count_id=count_id))
