"""Current balances are snapshots. Dates apply only to movement history."""
import csv
import re
from io import StringIO

from flask import Blueprint, Response, abort, g, render_template, request

from common import Pagination, categories, date_filters, date_range, query_id, roles_required
from db import one, rows
from purchasing import purchase_tasks

reports = Blueprint("reports", __name__)
MOVEMENTS = """
    FROM stock_movements m JOIN products p ON p.product_id=m.product_id
    JOIN users u ON u.user_id=m.user_id LEFT JOIN suppliers s ON s.supplier_id=m.supplier_id
    LEFT JOIN quotation_offers o ON o.quote_id=m.quote_id AND o.supplier_id=m.supplier_id
    LEFT JOIN receipt_movements x ON x.movement_id=m.movement_id
    LEFT JOIN goods_receipts gr ON x.grn_id=gr.grn_id
    LEFT JOIN purchase_orders po ON gr.po_id=po.po_id
    LEFT JOIN vendor_quotes v ON v.pr_id=po.pr_id AND v.supplier_id=po.supplier_id
"""
DETAILS = """
    SELECT m.movement_id,m.movement_date,m.movement_type,m.quantity,m.reference_no,m.remarks,
           p.sku,p.product_name,u.name AS actor,s.name AS supplier,
           m.invoice_no,m.received_on,m.purchase_unit_cost,m.wac_before,m.wac_after,
           m.balance_after,m.quote_id,COALESCE(o.quotation_no,v.quotation_no) AS quotation_no,
           po.pr_id,po.po_id,gr.grn_id
"""
NEWEST = " ORDER BY m.movement_date DESC,m.movement_id DESC"


def where(clauses):
    return " WHERE " + " AND ".join(clauses) if clauses else ""


def filters():
    category = query_id("category")
    start, end = date_range()
    clauses, params = date_filters(start, end)
    if category:
        clauses.append("p.category_id=%s")
        params.append(category)
    return dict(category=category, start=start, end=end, categories=categories()), clauses, params


def monthly(clauses, params):
    return rows("""
        SELECT DATE_FORMAT(m.movement_date,'%Y-%m') AS month,
               SUM(IF(m.movement_type='IN',m.quantity,0)) AS incoming,
               SUM(IF(m.movement_type='OUT',m.quantity,0)) AS outgoing
        FROM stock_movements m JOIN products p ON p.product_id=m.product_id
    """ + where(clauses) + " GROUP BY month ORDER BY month DESC", params)


@reports.get("/dashboard")
def dashboard():
    options, clauses, params = filters()
    scope = " WHERE p.category_id=%s" if options["category"] else ""
    values = (options["category"],) if scope else ()
    kpi = one("""
        SELECT COUNT(IF(p.is_active,1,NULL)) AS active,
               COUNT(IF(p.is_active AND p.current_stock BETWEEN 1 AND p.reorder_level,1,NULL)) AS low,
               COUNT(IF(p.is_active AND p.current_stock=0,1,NULL)) AS out_of_stock,
               COALESCE(SUM(p.current_stock*p.unit_cost),0) AS total
        FROM products p
    """ + scope, values)
    breakdown = rows("""
        SELECT c.category_name, SUM(p.current_stock*p.unit_cost) AS amount
        FROM products p JOIN categories c ON c.category_id=p.category_id
    """ + scope + " GROUP BY c.category_id,c.category_name ORDER BY amount DESC", values)
    recent = rows(DETAILS + MOVEMENTS + where(clauses) + NEWEST + " LIMIT 5", params)
    months = monthly(clauses, params)
    count_tasks = 0
    if g.user["role"] == "MANAGER":
        count_tasks = one("SELECT COUNT(*) AS n FROM stock_counts WHERE status='SUBMITTED'")["n"]
    elif g.user["role"] == "STAFF":
        count_tasks = one("SELECT COUNT(*) AS n FROM stock_counts WHERE status='RETURNED' AND requested_by=%s",
                          (g.user["user_id"],))["n"]
    return render_template("dashboard.html", kpi=kpi, breakdown=breakdown, recent=recent,
                           months=months[:6][::-1], tasks=purchase_tasks(), count_tasks=count_tasks, **options)


@reports.get("/transactions")
def history():
    options, clauses, params = filters()
    product = query_id("product")
    actor = query_id("user")
    supplier = query_id("supplier")
    kind = request.args.get("type", "")
    keyword = request.args.get("q", "").strip()
    if kind not in ("", "IN", "OUT"):
        abort(400)
    for clause, value in [("m.product_id=%s", product), ("m.user_id=%s", actor),
                          ("m.supplier_id=%s", supplier), ("m.movement_type=%s", kind)]:
        if value:
            clauses.append(clause)
            params.append(value)
    document = re.fullmatch(r"(PR|PO|GRN)-([0-9]{1,10})", keyword.upper())
    if document:
        column = {"PR": "po.pr_id", "PO": "po.po_id", "GRN": "gr.grn_id"}[document[1]]
        clauses.append(column + "=%s")
        params.append(int(document[2]))
    elif keyword:
        clauses.append("""(LOCATE(%s,p.sku)>0 OR LOCATE(%s,p.product_name)>0
                        OR LOCATE(%s,m.reference_no)>0 OR LOCATE(%s,m.remarks)>0
                        OR LOCATE(%s,m.invoice_no)>0 OR LOCATE(%s,COALESCE(o.quotation_no,v.quotation_no))>0
                        OR LOCATE(%s,CONCAT('PR-',po.pr_id))>0)""")
        params.extend([keyword] * 7)
    scope = MOVEMENTS + where(clauses)
    pager = Pagination(one("SELECT COUNT(*) AS total" + scope, params)["total"])
    movements = rows(DETAILS + scope + NEWEST + " LIMIT %s OFFSET %s", [*params, pager.size, pager.offset])
    products = rows("SELECT product_id,sku,product_name FROM products ORDER BY sku")
    actors = rows("""SELECT DISTINCT u.user_id,u.name FROM users u JOIN stock_movements m
                     ON u.user_id=m.user_id ORDER BY u.name""")
    suppliers = rows("SELECT supplier_id,name FROM suppliers ORDER BY name")
    return render_template("history.html", movements=movements, products=products, actors=actors,
                           suppliers=suppliers, product=product, actor=actor, supplier=supplier,
                           kind=kind, q=keyword, pager=pager, **options)


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_csv(filename, headers, records):
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(headers)
    for record in records:
        writer.writerow([csv_cell(value) for value in record])
    return Response("\ufeff" + stream.getvalue(), content_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'})


@reports.get("/reports")
@roles_required("ADMIN", "MANAGER")
def report():
    options, clauses, params = filters()
    months = monthly(clauses, params)
    top = rows("""
        SELECT p.sku,p.product_name,SUM(m.quantity) AS units FROM stock_movements m
        JOIN products p ON p.product_id=m.product_id
    """ + where(clauses + ["m.movement_type='OUT'"]) +
               " GROUP BY p.product_id ORDER BY units DESC,p.sku LIMIT 5", params)
    stock = rows("""
        SELECT p.sku,p.product_name,c.category_name,p.current_stock,p.reorder_level
        FROM products p JOIN categories c ON c.category_id=p.category_id
        WHERE p.is_active=1 AND p.current_stock<=p.reorder_level
    """ + (" AND p.category_id=%s" if options["category"] else "") +
                 " ORDER BY p.current_stock,p.sku", (options["category"],) if options["category"] else ())
    download = request.args.get("csv")
    if download == "bulanan":
        return export_csv("stockwise-bulanan", ["Bulan", "Masuk", "Keluar"],
                          ((m["month"], m["incoming"], m["outgoing"]) for m in months))
    if download == "stok":
        return export_csv("stockwise-stok", ["SKU", "Produk", "Kategori", "Baki", "Paras pesanan", "Status"],
                          ((p["sku"], p["product_name"], p["category_name"], p["current_stock"],
                            p["reorder_level"], "Rendah" if p["current_stock"] else "Habis") for p in stock))
    if download == "transaksi":
        data = rows(DETAILS + MOVEMENTS + where(clauses) + NEWEST, params)
        return export_csv("stockwise-transaksi",
                          ["ID", "Tarikh", "Jenis", "Kuantiti", "Rujukan", "Catatan",
                           "SKU", "Produk", "Pengguna", "Pembekal", "No. invois", "Tarikh terima",
                           "Harga invois seunit", "WAC sebelum", "WAC selepas", "Baki selepas",
                           "ID pesanan lama", "No. sebut harga", "ID PR", "ID PO", "ID GRN"],
                          (m.values() for m in data))
    if download:
        abort(400)
    return render_template("reports.html", months=months, stock=stock, top=top, **options)
