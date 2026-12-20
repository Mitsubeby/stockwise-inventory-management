"""Integration tests on a fresh, uniquely named database in the local demo instance."""
import csv
import io
import re
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from mysql.connector import DatabaseError
from werkzeug.security import generate_password_hash

import inventory
from app import app
from run import ROOT, PORT, owner, start_database

PASSWORD = secrets.token_urlsafe(16)


def hidden(html, name):
    return re.search(f'name="{name}" value="([^"]+)"', html)[1]


class StockWise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start_database()
        cls.original_config = app.config["MYSQL"]
        cls.schema = "swtest_" + uuid4().hex[:12]
        cls.account = cls.schema + "@localhost"
        cls.db = owner()
        cls.cursor = cls.db.cursor()
        cls.addClassCleanup(cls.cleanup_db)
        cls.cursor.execute(f"CREATE DATABASE {cls.schema}")
        cls.cursor.execute(f"USE {cls.schema}")
        for statement in (ROOT / "data/schema.sql").read_text().split(";"):
            if statement.strip():
                cls.cursor.execute(statement)
        password = secrets.token_hex(24)
        cls.cursor.execute(f"CREATE USER {cls.account} IDENTIFIED BY %s", (password,))
        grants = (ROOT / "data/permissions.sql").read_text().replace("stockwise_db", cls.schema)
        for statement in grants.replace("'stockwise_app'@'localhost'", cls.account).split(";"):
            if statement.strip():
                cls.cursor.execute(statement)
        app.config.update(TESTING=True, MYSQL=dict(host="127.0.0.1", port=PORT, database=cls.schema,
                                                  user=cls.schema, password=password))
        cls.hashed = generate_password_hash(PASSWORD)

    @classmethod
    def cleanup_db(cls):
        app.config.update(TESTING=False, MYSQL=cls.original_config)
        cls.cursor.execute(f"DROP USER IF EXISTS {cls.account}")
        cls.cursor.execute(f"DROP DATABASE IF EXISTS {cls.schema}")
        cls.cursor.close()
        cls.db.close()

    def setUp(self):
        for table in ("user_sessions", "stock_count_events", "stock_count_items", "stock_counts",
                      "receipt_movements", "goods_receipts", "order_items", "purchase_orders",
                      "purchase_events", "vendor_prices", "vendor_quotes", "request_items",
                      "purchase_requests", "stock_movements", "quotation_offers", "quotations", "products",
                      "categories", "users", "suppliers"):
            self.cursor.execute(f"DELETE FROM {table}")
        self.cursor.execute("INSERT INTO categories(category_id,category_name) VALUES(1,'Networking')")
        self.cursor.execute("""INSERT INTO products(product_id,category_id,sku,product_name,unit_cost,reorder_level)
                               VALUES (1,1,'NET-001','Kabel rangkaian',12.50,15)""")
        self.cursor.execute("INSERT INTO suppliers(supplier_id,name) VALUES(1,'Pembekal')")
        for uid, role in enumerate(("ADMIN", "STAFF", "MANAGER"), 1):
            self.cursor.execute("""INSERT INTO users(user_id,name,email,password_hash,role)
                                   VALUES (%s,%s,%s,%s,%s)""",
                                (uid, role, role.lower() + "@test.invalid", self.hashed, role))
        self.client = app.test_client()

    def scalar(self, sql):
        self.cursor.execute(sql)
        return self.cursor.fetchall()[0][0]

    def login(self, role="staff", client=None, password=PASSWORD, expected=302):
        client = client or self.client
        token = hidden(client.get("/login").text, "csrf_token")
        response = client.post("/login", data={"email": role+"@test.invalid", "password": password,
                                                "csrf_token": token})
        self.assertEqual(response.status_code, expected)
        if expected == 302:
            self.assertEqual(response.location, "/dashboard")

    def form(self, path, client=None):
        html = (client or self.client).get(path).text
        data = {"csrf_token": hidden(html, "csrf_token")}
        if "request_key" in html:
            data.update(request_key=hidden(html, "request_key"), product_id="1", supplier_id="1",
                        remarks="Kegunaan operasi", quantity="50")
        if path.startswith("/stok-masuk"):
            data.update(invoice_no="INV-1", received_on=inventory.today().isoformat(),
                        purchase_unit_cost="12.50")
        return data

    def preview(self, path, data, client=None):
        response = (client or self.client).post(path, data=data)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Belum direkod", response.text)
        return dict(data, review=hidden(response.text, "review"), action="confirm")

    def roles(self):
        for role in ("staff", "admin", "manager"):
            if not hasattr(self, role):
                client = app.test_client()
                self.login(role, client)
                setattr(self, role, client)

    def start_pr(self, **items):
        self.roles()
        data = dict(self.form("/requests/new", self.staff), purpose="Keperluan operasi <A>",
                    estimate="700.00", **items)
        response = self.staff.post("/requests/new", data=data)
        self.assertEqual(response.status_code, 302)
        self.pr = response.location
        self.pid = int(self.pr.split("/")[-1])
        self.assertEqual(self.staff.post("/requests/new", data=data).location, self.pr)
        self.assertIn("Keperluan operasi &lt;A&gt;", self.manager.get(self.pr).text)

    def stage(self):
        return self.scalar(f"SELECT stage FROM purchase_requests WHERE pr_id={self.pid}")

    def action(self, client, path, **fields):
        revision = self.scalar(f"SELECT revision FROM purchase_requests WHERE pr_id={self.pid}")
        data = dict(self.form(self.pr, client), revision=str(revision), **fields)
        response = client.post(self.pr + path, data=data)
        self.assertEqual(response.status_code, 302)
        return data

    def approve(self, **fields):
        return self.action(self.manager, "/decision", action="approve", **fields)

    def quote(self, sid, **prices):
        return self.action(self.admin, f"/quotation/{sid}", quotation_no=f"QT-{sid}", delivery_days="3", **prices)

    def receipt_path(self, sid=1):
        po = self.scalar(f"SELECT po_id FROM purchase_orders WHERE pr_id={self.pid} AND supplier_id={sid}")
        return f"/orders/{po}/receive"

    def prepare_order(self, qty="50", price="12.50", budget="700.00"):
        self.start_pr(qty_1=qty)
        self.approve(budget=budget)
        self.quote(1, price_1=price)
        self.action(self.admin, "/propose", vendor_1="1")
        self.approve()
        self.assertEqual(self.stage(), "ORDERED")
        return self.receipt_path()

    def delivery(self, path, client=None, **items):
        return dict(self.form(path, client), invoice_no="INV-1", received_on=inventory.today().isoformat(),
                    **items)

    def receive(self):
        path = self.prepare_order()
        data = self.preview(path, self.delivery(path, qty_1="50", price_1="12.50"))
        self.assertEqual(self.client.post(path, data=data).status_code, 302)

    def verify_stock(self, expected):
        self.assertEqual(self.scalar("SELECT current_stock FROM products WHERE product_id=1"), expected)
        self.assertEqual(self.scalar("""SELECT COALESCE(SUM(IF(movement_type='IN',quantity,-quantity)),0)
                                       FROM stock_movements WHERE product_id=1"""), expected)

    def extra_items(self):
        self.cursor.execute("INSERT INTO suppliers(supplier_id,name) VALUES(2,'Sinar')")
        self.cursor.execute("""INSERT INTO products(product_id,category_id,sku,product_name)
                               VALUES (2,1,'IT-001','Tetikus'),(3,1,'OFF-001','Kertas')""")

    def test_vendor_to_partial_to_wac(self):
        self.login("admin")
        self.receive()
        path = self.prepare_order(qty="30", price="11.80")
        self.verify_stock(50)
        self.assertIn("Menunggu barang", self.client.get(self.pr).text)
        data = self.delivery(path, self.staff, qty_1="20", price_1="11.80")
        data.update(invoice_no="INV-20", product_id="999", supplier_id="2")
        post = self.preview(path, data, self.staff)
        self.verify_stock(50)
        self.assertEqual(self.staff.post(path, data=post).status_code, 302)
        self.verify_stock(70)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products"), Decimal("12.30"))
        self.assertEqual(self.scalar("SELECT supplier_id FROM stock_movements WHERE invoice_no='INV-20'"), 1)
        self.assertEqual(self.stage(), "PARTIAL")
        self.assertIn("Diterima sebahagian", self.client.get(self.pr).text)
        self.assertEqual(self.staff.post(path, data=post).status_code, 422)
        data = self.delivery(path, self.staff, qty_1="11", price_1="11.80")
        self.assertEqual(self.staff.post(path, data=data).status_code, 422)
        data.update(qty_1="10", invoice_no="INV-10")
        post = self.preview(path, data, self.staff)
        self.assertEqual(self.staff.post(path, data=post).status_code, 302)
        self.verify_stock(80)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products"), Decimal("12.2375"))
        self.assertEqual(self.stage(), "COMPLETED")
        self.assertIn("RM979.00", self.client.get("/dashboard").text)
        self.assertIn("WAC RM12.30 → RM12.24", self.client.get("/transactions?q=INV-10").text)
        self.assertIn("INV-20", self.client.get("/transactions?q=QT-1").text)
        self.assertIn("QT-1", self.client.get("/reports?csv=transaksi").text)
        self.assertEqual(self.staff.post(path, data=post).status_code, 409)
        self.assertEqual(self.staff.post("/stok-keluar", data=self.form("/stok-keluar", self.staff)).status_code, 302)
        self.verify_stock(30)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products"), Decimal("12.2375"))

    def test_multi_item_split_and_separate_receipts(self):
        self.extra_items()
        self.start_pr(qty_1="30", qty_2="10", qty_3="5")
        self.assertEqual(self.stage(), "SUBMITTED")
        self.assertEqual(self.admin.post(self.pr+"/quotation/1", data=self.form(self.pr, self.admin)).status_code, 409)
        self.approve(budget="700")
        self.quote(1, price_1="11.80", price_2="22", price_3="15")
        self.quote(2, price_1="12.50", price_2="20")
        self.assertIn("Tiada tawaran", self.admin.get(self.pr).text)
        self.assertNotIn("QT-2", self.staff.get(self.pr).text)
        self.action(self.admin, "/propose", vendor_1="1", vendor_2="2", vendor_3="2")
        self.assertEqual(self.stage(), "QUOTING")
        self.action(self.admin, "/propose", vendor_1="1", vendor_2="2", vendor_3="1", price_1="0.05")
        self.assertEqual(self.stage(), "REVIEW")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM purchase_orders"), 0)
        self.assertIn("RM629.00", self.manager.get(self.pr).text)
        final = self.approve()
        self.assertEqual(self.manager.post(self.pr+"/decision", data=final).status_code, 409)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM purchase_orders"), 2)
        self.assertEqual(self.scalar("SELECT SUM(quantity*price) FROM order_items"), 629)
        self.verify_stock(0)
        path = self.receipt_path()
        self.assertEqual(self.manager.get(path).status_code, 403)
        data = self.delivery(path, self.staff, qty_1="20", price_1="11.90", qty_3="5", price_3="15")
        self.assertEqual(self.staff.post(path, data=dict(data, qty_2="1")).status_code, 422)
        first = self.preview(path, data, self.staff)
        response = self.staff.post(path, data=first)
        self.assertEqual(response.status_code, 302)
        self.assertIn("INV-1", self.staff.get(response.location).text)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM goods_receipts"), 1)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM receipt_movements"), 2)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products WHERE product_id=1"), Decimal("11.90"))
        self.assertIn("2 rekod", self.manager.get(f"/transactions?q=PR-{self.pid}").text)
        self.verify_stock(20)
        data = self.delivery(path, self.staff, qty_1="10", price_1="11.80")
        data.update(invoice_no="INV-2")
        self.assertEqual(self.staff.post(path, data=self.preview(path, data, self.staff)).status_code, 302)
        self.assertEqual(self.stage(), "PARTIAL")
        self.assertIn("1 PO menunggu", self.staff.get("/stok-masuk").text)
        path = self.receipt_path(2)
        data = self.delivery(path, self.admin, qty_2="10", price_2="27")
        self.assertEqual(self.admin.post(path, data=data).status_code, 422)  # 629 + 2 + 70
        data.update(price_2="20", invoice_no="INV-3")
        self.assertEqual(self.admin.post(path, data=self.preview(path, data, self.admin)).status_code, 302)
        self.assertEqual(self.stage(), "COMPLETED")
        self.assertIn("0 PO menunggu", self.staff.get("/stok-masuk").text)
        self.assertEqual(self.scalar("SELECT SUM(current_stock) FROM products"), 45)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM goods_receipts"), 3)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM receipt_movements"), 4)

    def test_authorization_revisions_returns_and_rejection(self):
        self.start_pr(qty_1="4")
        for client in (self.staff, self.admin):
            self.assertEqual(client.post(self.pr+"/decision", data=self.form(self.pr, client)).status_code, 403)
            self.assertEqual(client.post("/stok-masuk", data=self.form("/stok-masuk", client)).status_code, 409)
        for client in (self.manager, self.staff):
            self.assertEqual(client.get(self.pr+"/quotation/1").status_code, 403)
            self.assertEqual(client.post(self.pr+"/propose", data=self.form(self.pr, client)).status_code, 403)
        for client in (self.manager, self.admin):
            self.assertEqual(client.get("/requests/new").status_code, 403)
        self.assertEqual(self.manager.post(self.pr+"/decision", data={}).status_code, 400)
        self.assertEqual(self.manager.post(self.pr+"/decision", data=self.form(self.pr, self.manager)).status_code, 409)
        self.action(self.manager, "/decision", action="return", note="Semak kuantiti")
        self.assertIn("Semak kuantiti", self.staff.get(self.pr).text)
        edit = self.form(self.pr+"/edit", self.staff)
        edit.update(revision="2", purpose="Pindaan", estimate="80", qty_1="6")
        self.assertEqual(self.staff.post(self.pr+"/edit", data=edit).status_code, 302)
        self.assertEqual(self.stage(), "SUBMITTED")
        self.assertEqual(self.scalar("SELECT quantity FROM request_items"), 6)
        self.approve(budget="80")
        stale = self.quote(1, price_1="12.50")
        self.assertEqual(self.admin.post(self.pr+"/quotation/1", data=stale).status_code, 409)
        self.action(self.admin, "/propose", vendor_1="1")
        self.action(self.manager, "/decision", action="return", note="Semak harga")
        self.assertEqual(self.stage(), "QUOTING")
        self.quote(1, price_1="12.00")
        self.action(self.admin, "/propose", vendor_1="1")
        self.assertIn("RM72.00", self.manager.get(self.pr).text)
        self.action(self.manager, "/decision", action="reject", note="Tangguh dahulu")
        self.assertEqual(self.stage(), "REJECTED")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM purchase_orders"), 0)
        self.verify_stock(0)

    def test_budget_requires_manager_and_reason(self):
        self.start_pr(qty_1="10")
        self.approve(budget="100")
        self.quote(1, price_1="11")
        self.action(self.admin, "/propose", vendor_1="1")
        self.approve()
        self.assertEqual(self.stage(), "REVIEW")
        self.approve(increase="yes")
        self.assertEqual(self.stage(), "REVIEW")
        self.approve(increase="yes", note="Harga vendor terkini")
        self.assertEqual(self.scalar("SELECT budget FROM purchase_requests"), 110)
        path = self.receipt_path()
        data = self.delivery(path, self.staff, qty_1="5", price_1="12")
        self.assertIn("RM115.00", self.staff.post(path, data=data).text)
        self.verify_stock(0)
        self.assertEqual(self.admin.post(self.pr+"/budget", data=self.form(self.pr, self.admin)).status_code, 403)
        self.action(self.manager, "/budget", budget="115", note="Harga invois berubah")
        self.assertEqual(self.staff.post(path, data=self.preview(path, data, self.staff)).status_code, 302)
        self.verify_stock(5)

    def test_receipt_review_revalidates_before_commit(self):
        self.login()
        path = self.prepare_order()
        data = self.delivery(path, qty_1="10", price_1="12.50")
        for key, value in [("invoice_no", " "), ("price_1", "-5"), ("price_1", "1.223"),
                           ("price_1", "0"), ("received_on", "9999-12-01"), ("qty_1", "0")]:
            self.assertEqual(self.client.post(path, data={**data, key: value}).status_code, 422)
        post = self.preview(path, data)
        self.assertIn("semakan tamat", self.client.post(path, data=dict(post, qty_1="12")).text)
        self.assertIn("Semak WAC", self.client.post(path, data=dict(post, action="edit")).text)
        self.verify_stock(0)
        self.receive()
        self.assertIn("semakan tamat", self.client.post(path, data=post).text)
        self.verify_stock(50)

    def test_concurrent_receipts_cannot_overfill_order(self):
        path = self.prepare_order(qty="30", price="11.80")
        sync = Barrier(2)
        def worker():
            client = app.test_client()
            self.login(client=client)
            post = self.preview(path, self.delivery(path, client, qty_1="20", price_1="11.80"), client)
            sync.wait(timeout=15)
            return client.post(path, data=post).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(worker) for _ in range(2)]
            self.assertEqual(sorted(job.result() for job in jobs), [302, 422])
        self.verify_stock(20)
        self.assertEqual(self.scalar("SELECT received_qty FROM order_items"), 20)

    def test_access_follows_user_id_even_after_role_change(self):
        self.start_pr(qty_1="10")
        self.cursor.execute("UPDATE users SET role='STAFF' WHERE user_id=1")
        self.assertEqual(self.admin.get(self.pr).status_code, 403)
        self.assertNotIn("Keperluan operasi", self.admin.get("/requests").text)
        self.cursor.execute("UPDATE users SET role='MANAGER' WHERE user_id=2")
        attempt = dict(self.form(self.pr, self.staff), revision="1", action="approve", budget="200")
        self.assertEqual(self.staff.post(self.pr+"/decision", data=attempt).status_code, 403)
        self.assertEqual(self.stage(), "SUBMITTED")
        self.cursor.execute("UPDATE users SET role='ADMIN' WHERE user_id=1")
        self.approve(budget="200")
        self.quote(1, price_1="10")
        self.action(self.admin, "/propose", vendor_1="1")
        self.cursor.execute("UPDATE users SET role='MANAGER' WHERE user_id=1")
        attempt = dict(self.form(self.pr, self.admin), revision="4", action="approve")
        self.assertEqual(self.admin.post(self.pr+"/decision", data=attempt).status_code, 403)
        self.assertEqual(self.stage(), "REVIEW")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM purchase_orders"), 0)

    def test_legacy_order_can_finish_without_reopening_drafts(self):
        self.roles()
        self.cursor.execute("""INSERT INTO quotations
            (product_id,quantity,status,selected_supplier_id,created_by,request_key)
            VALUES (1,10,'PENDING',1,1,%s)""", (uuid4().hex,))
        old_id = self.cursor.lastrowid
        self.cursor.execute("""INSERT INTO quotation_offers(quote_id,supplier_id,quotation_no,price,delivery_days)
                               VALUES (%s,1,'QT-OLD',12.50,1)""", (old_id,))
        path = f"/stok-masuk?quote_id={old_id}"
        self.assertIn("QT-OLD", self.staff.get("/stok-masuk").text)
        self.assertIn("QT-OLD", self.manager.get("/quotations/archive").text)
        data = dict(self.form(path, self.staff), quantity="10")
        preview = self.staff.post(path, data=data)
        self.assertIn("Belum disimpan", preview.text)
        data.update(review=hidden(preview.text, "review"), action="confirm")
        self.assertEqual(self.staff.post(path, data=data).status_code, 302)
        self.assertEqual(self.scalar("SELECT status FROM quotations"), "COMPLETED")
        self.assertIn("INV-1", self.admin.get(f"/quotations/{old_id}").text)
        self.assertEqual(self.staff.get(path).status_code, 409)
        self.assertEqual(self.admin.post("/quotations/new", data=self.form("/products", self.admin)).status_code, 405)
        self.verify_stock(10)

    def test_adjustment_multi_item_approval_and_roles(self):
        self.roles()
        self.cursor.execute("UPDATE products SET current_stock=50 WHERE product_id=1")
        self.cursor.execute("""INSERT INTO products(product_id,category_id,sku,product_name,unit_cost,current_stock)
                               VALUES (2,1,'NET-002','Router',20,10)""")
        self.cursor.executemany("""INSERT INTO stock_movements(product_id,user_id,movement_type,quantity)
                                   VALUES (%s,1,'IN',%s)""", [(1,50),(2,10)])
        page = self.staff.get("/adjustments/new").text
        data = dict(csrf_token=hidden(page,"csrf_token"), request_key=hidden(page,"request_key"),
                    snapshot_1=hidden(page,"snapshot_1"), snapshot_2=hidden(page,"snapshot_2"),
                    qty_1="47", reason_1="Rosak", qty_2="12", reason_2="Lebihan")
        result = self.staff.post("/adjustments/new", data=data)
        self.assertEqual(result.status_code,302)
        url = result.location
        self.assertEqual(self.staff.post("/adjustments/new", data=data).location,url)
        self.assertEqual(self.scalar("SELECT SUM(current_stock) FROM products"),60)
        detail = self.manager.get(url).text
        decision = dict(csrf_token=hidden(detail,"csrf_token"), revision=hidden(detail,"revision"), action="approve")
        for client in (self.staff, self.admin):
            client_token = hidden(client.get(url).text,"csrf_token")
            self.assertEqual(client.post(url+"/decision",data=dict(decision,csrf_token=client_token)).status_code,403)
        self.assertEqual(self.manager.post(url+"/decision",data=decision).status_code,302)
        self.assertEqual(self.manager.post(url+"/decision",data=decision).status_code,409)
        self.assertEqual(self.scalar("SELECT current_stock FROM products WHERE product_id=1"),47)
        self.assertEqual(self.scalar("SELECT current_stock FROM products WHERE product_id=2"),12)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products WHERE product_id=1"),Decimal("12.50"))
        reference = "ADJ-" + url.rsplit("/",1)[-1]
        self.assertEqual(self.scalar(f"SELECT COUNT(*) FROM stock_movements WHERE reference_no='{reference}'"),2)
        self.assertIn(reference, self.staff.get("/transactions?q="+reference).text)

    def test_adjustment_stale_return_recount_and_no_change(self):
        self.roles()
        page = self.staff.get("/adjustments/new").text
        data = dict(csrf_token=hidden(page,"csrf_token"), request_key=hidden(page,"request_key"),
                    snapshot_1=hidden(page,"snapshot_1"), qty_1="0")
        response = self.staff.post("/adjustments/new",data=data)
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.scalar("SELECT status FROM stock_counts"),"MATCHED")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM stock_movements"),0)
        self.cursor.execute("UPDATE products SET current_stock=5 WHERE product_id=1")
        page = self.staff.get("/adjustments/new").text
        data = dict(csrf_token=hidden(page,"csrf_token"), request_key=hidden(page,"request_key"),
                    snapshot_1=hidden(page,"snapshot_1"), qty_1="4",reason_1="Kiraan")
        url = self.staff.post("/adjustments/new",data=data).location
        self.cursor.execute("INSERT INTO stock_movements(product_id,user_id,movement_type,quantity) VALUES(1,1,'IN',1)")
        page = self.manager.get(url).text
        decision = dict(csrf_token=hidden(page,"csrf_token"),revision=hidden(page,"revision"),action="approve")
        self.assertIn("berubah",self.manager.post(url+"/decision",data=decision,follow_redirects=True).text)
        self.assertEqual(self.scalar("SELECT current_stock FROM products"),5)
        decision.update(action="return",note="Kira semula")
        self.assertEqual(self.manager.post(url+"/decision",data=decision).status_code,302)
        edit = self.staff.get(url+"/edit").text
        data.update(csrf_token=hidden(edit,"csrf_token"),request_key=hidden(edit,"request_key"),
                    snapshot_1=hidden(edit,"snapshot_1"),revision=hidden(edit,"revision"))
        self.assertEqual(self.staff.post(url+"/edit",data=data).status_code,302)
        self.assertEqual(self.scalar(f"SELECT status FROM stock_counts WHERE count_id={int(url.rsplit('/',1)[-1])}"),"SUBMITTED")

    def test_adjustment_zero_cost_requires_review(self):
        self.roles()
        self.cursor.execute("UPDATE products SET unit_cost=0 WHERE product_id=1")
        page = self.staff.get("/adjustments/new").text
        data = dict(csrf_token=hidden(page,"csrf_token"), request_key=hidden(page,"request_key"),
                    snapshot_1=hidden(page,"snapshot_1"), qty_1="3",reason_1="Lebihan ditemui")
        url = self.staff.post("/adjustments/new",data=data).location
        page = self.manager.get(url).text
        decision = dict(csrf_token=hidden(page,"csrf_token"),revision=hidden(page,"revision"),action="approve")
        self.assertIn("kos disemak",self.manager.post(url+"/decision",data=decision,follow_redirects=True).text)
        self.assertEqual(self.scalar("SELECT current_stock FROM products"),0)
        decision["cost_1"] = "12.50"
        self.assertEqual(self.manager.post(url+"/decision",data=decision).status_code,302)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products"),Decimal("12.50"))
        self.assertEqual(self.scalar("SELECT current_stock FROM products"),3)

    def test_copied_session_revoked_on_logout(self):
        self.login()
        cookie_name = app.config["SESSION_COOKIE_NAME"]
        cookie_value = self.client.get_cookie(cookie_name).value
        copied = app.test_client()
        copied.set_cookie(cookie_name, cookie_value)
        self.assertEqual(copied.get("/products").status_code, 200)
        self.assertEqual(self.client.post("/logout", data=self.form("/products")).status_code, 302)
        self.assertEqual(copied.get("/products").location, "/login")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM user_sessions"), 0)

    def test_expired_session_rejected(self):
        self.login()
        self.cursor.execute("UPDATE user_sessions SET expires_at=DATE_SUB(UTC_TIMESTAMP(), INTERVAL 1 SECOND)")
        self.assertEqual(self.client.get("/products").location, "/login")

    def test_deactivated_user_session_stays_revoked_after_reactivation(self):
        self.roles()
        cookie_name = app.config["SESSION_COOKIE_NAME"]
        cookie_value = self.staff.get_cookie(cookie_name).value
        data = dict(self.form("/users/2/edit", self.admin), name="STAFF",
                    email="staff@test.invalid", role="STAFF", password="")
        self.assertEqual(self.admin.post("/users/2/edit", data=data).status_code, 302)
        self.assertEqual(self.staff.get("/products").location, "/login")
        data["active"] = "1"
        self.assertEqual(self.admin.post("/users/2/edit", data=data).status_code, 302)
        self.staff.set_cookie(cookie_name, cookie_value)
        self.assertEqual(self.staff.get("/products").location, "/login")

    def test_login_injection_and_other_staff_record_access(self):
        token = hidden(self.client.get("/login").text, "csrf_token")
        attempt = self.client.post("/login", data={"email": "' OR 1=1 -- ", "password": PASSWORD,
                                                    "csrf_token": token})
        self.assertEqual(attempt.status_code, 401)
        self.start_pr(qty_1="4")
        self.cursor.execute("""INSERT INTO users(user_id,name,email,password_hash,role)
                               VALUES(4,'Other Staff','other@test.invalid',%s,'STAFF')""", (self.hashed,))
        other = app.test_client()
        token = hidden(other.get("/login").text, "csrf_token")
        self.assertEqual(other.post("/login", data={"email":"other@test.invalid","password":PASSWORD,
                                                    "csrf_token":token}).status_code,302)
        self.assertEqual(other.get(self.pr).status_code,403)
        self.assertNotIn("Keperluan operasi", other.get("/requests").text)

    def test_login_session_logout_and_csrf(self):
        self.assertEqual(self.client.get("/products").location, "/login")
        self.assertEqual(self.client.get("/quotations").location, "/login")
        self.assertEqual(self.client.get("/siapa-saya").status_code, 401)
        self.assertEqual(self.client.post("/login", data={}).status_code, 400)
        self.login(password="wrong", expected=401)
        self.login()
        self.assertEqual(self.client.get("/login").location, "/dashboard")
        self.assertIn("ID pengguna yang sedang log masuk: 2", self.client.get("/siapa-saya").text)
        self.assertEqual(self.client.post("/stok-keluar", data={"quantity": "5"}).status_code, 400)
        self.client.post("/logout", data=self.form("/products"))
        self.assertEqual(self.client.get("/siapa-saya").status_code, 401)
        self.cursor.execute("UPDATE users SET is_active=0 WHERE user_id=2")
        self.login(expected=401)

    def test_role_enforcement_and_revocation(self):
        self.login("manager")
        token = self.form("/products")
        for path in ("/stok-keluar", "/stok-masuk", "/users/new", "/products/new", "/suppliers/new"):
            self.assertEqual(self.client.get(path).status_code, 403)
            self.assertEqual(self.client.post(path, data=token).status_code, 403)
        self.assertEqual(self.client.get("/reports").status_code, 200)
        self.cursor.execute("UPDATE users SET role='STAFF' WHERE user_id=3")
        for path in ("/users", "/suppliers", "/reports?csv=stok"):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.cursor.execute("UPDATE users SET is_active=0 WHERE user_id=3")
        self.assertEqual(self.client.get("/siapa-saya").status_code, 401)
        self.verify_stock(0)

    def test_atomic_movement_and_retry(self):
        self.login()
        self.receive()
        self.verify_stock(50)
        data = self.form("/stok-keluar")
        data["quantity"] = "10"
        self.assertEqual(self.client.post("/stok-keluar", data=data).status_code, 302)
        self.assertEqual(self.client.post("/stok-keluar", data=data).status_code, 422)
        self.verify_stock(40)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM stock_movements"), 2)
        self.assertEqual(self.scalar("SELECT user_id FROM stock_movements WHERE movement_type='OUT'"), 2)
        self.assertIsNone(self.scalar("SELECT supplier_id FROM stock_movements WHERE movement_type='OUT'"))
        self.assertIn("RM500.00", self.client.get("/dashboard").text)

    def test_invalid_quantity_stock_and_supplier(self):
        self.login()
        self.receive()
        for qty in ["-1","0","3.5","51","4294967296","a"]:
            data = self.form("/stok-keluar")
            data["quantity"] = qty
            self.assertEqual(self.client.post("/stok-keluar", data=data).status_code, 422)
        path = self.prepare_order()
        data = self.delivery(path, qty_1="10", price_1="12.50")
        self.cursor.execute("UPDATE suppliers SET is_active=0")
        self.assertEqual(self.client.post(path, data=data).status_code, 422)
        self.cursor.execute("UPDATE products SET is_active=0")
        self.assertEqual(self.client.post("/stok-keluar", data=self.form("/stok-keluar")).status_code, 422)
        self.verify_stock(50)

    def test_parallel_out(self):
        self.login()
        self.receive()
        sync = Barrier(2)
        def worker():
            client = app.test_client()
            self.login(client=client)
            data = self.form("/stok-keluar", client)
            data["quantity"] = "35"
            sync.wait(timeout=15)
            return client.post("/stok-keluar", data=data).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(worker) for _ in range(2)]
            self.assertEqual(sorted(job.result() for job in jobs), [302, 422])
        self.verify_stock(15)

    def test_mid_transaction_failure(self):
        self.login()
        self.extra_items()
        self.start_pr(qty_1="5", qty_2="10")
        self.approve(budget="700")
        self.quote(1, price_1="12.50", price_2="20")
        self.action(self.admin, "/propose", vendor_1="1", vendor_2="1")
        self.approve()
        path = self.receipt_path()
        data = self.preview(path, self.delivery(path, qty_1="5", price_1="12.50", qty_2="10", price_2="20"))
        real_write = inventory.write
        def simulate_failure(sql, params):
            if "UPDATE products" in sql and params[-1] == 2:
                raise DatabaseError("Test rollback", errno=2000)
            return real_write(sql, params)
        with patch.object(inventory, "write", simulate_failure):
            with self.assertLogs(app.logger, level="ERROR"):
                self.assertEqual(self.client.post(path, data=data).status_code, 503)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM goods_receipts"), 0)
        self.assertEqual(self.scalar("SELECT SUM(received_qty) FROM order_items"), 0)
        self.verify_stock(0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM stock_movements"), 0)

    def test_admin_catalog_forms(self):
        self.login("admin")
        data = dict(self.form("/products/new"), product_name="Buku <A>", sku="OFF-1",
                    category_id="1", unit_cost="2.20", reorder_level="3", active="1", current_stock="900")
        self.assertEqual(self.client.post("/products/new", data=data).status_code, 302)
        self.assertIn("SKU sudah digunakan", self.client.post("/products/new", data=data).text)
        self.assertIn("Buku &lt;A&gt;", self.client.get("/products?q=OFF-1").text)
        self.assertEqual(self.scalar("SELECT current_stock FROM products WHERE sku='OFF-1'"), 0)
        self.assertEqual(self.scalar("SELECT unit_cost FROM products WHERE sku='OFF-1'"), 0)
        product_id = self.scalar("SELECT product_id FROM products WHERE sku='OFF-1'")
        data.pop("active")
        self.assertEqual(self.client.post(f"/products/{product_id}/edit", data=data).status_code, 302)
        self.assertIn("OFF-1", self.client.get("/products?status=arkib").text)
        data = dict(self.form("/suppliers/new"), name="Stor ABC", active="1")
        self.assertEqual(self.client.post("/suppliers/new", data=data).status_code, 302)
        self.assertIn("Stor ABC", self.client.get("/suppliers?q=ABC").text)
        data = dict(self.form("/users/new"), name="Baru", email="baru@test.invalid",
                    role="STAFF", password=PASSWORD, active="1")
        self.assertEqual(self.client.post("/users/new", data=data).status_code, 302)
        self.assertIn("sudah digunakan", self.client.post("/users/new", data=data).text)
        self.assertNotEqual(self.scalar("SELECT password_hash FROM users WHERE name='Baru'"), PASSWORD)
        self.assertIn("Kekalkan akses", self.client.post("/users/1/edit", data=data).text)

    def test_pagination_preserves_filters_totals_and_full_export(self):
        self.login("admin")
        self.cursor.executemany("""
            INSERT INTO stock_movements(product_id,user_id,movement_type,quantity,remarks,movement_date)
            VALUES (1,1,'IN',1,%s,'2026-12-19 12:00:00')
        """, [(f"batch-{i:02d}",) for i in range(23)])
        self.cursor.execute("UPDATE products SET current_stock=23 WHERE product_id=1")
        self.cursor.executemany("""
            INSERT INTO products(category_id,sku,product_name,current_stock,reorder_level)
            VALUES (1,%s,'Cable',0,1)
        """, [(f"NET-{i:03d}",) for i in range(2, 13)])

        path = "/transactions?q=batch&type=IN&mula=2026-12-19&akhir=2026-12-19"
        first = self.client.get(path).text
        self.assertIn("23 rekod", first)
        self.assertIn("q=batch&amp;type=IN&amp;mula=2026-12-19&amp;akhir=2026-12-19&amp;page=2", first)
        batches = []
        for page, count in [(1, 10), (2, 10), (3, 3)]:
            html = self.client.get(path + f"&page={page}").text
            matches = re.findall(r"batch-(\d+)", html)
            self.assertEqual(len(matches), count)
            batches.extend(map(int, matches))
        self.assertEqual(batches, list(reversed(range(23))))
        self.assertIn("21–23", self.client.get(path + "&page=999").text)
        self.assertIn("0 rekod", self.client.get("/transactions?type=OUT").text)
        self.assertEqual(self.client.get("/transactions?page=-1").status_code, 400)
        export = self.client.get("/reports?csv=transaksi")
        self.assertEqual(len(list(csv.reader(io.StringIO(export.text)))), 24)
        products = self.client.get("/products?q=NET&page=2").text
        self.assertIn("12 produk · 23 unit", products)
        self.assertIn("NET-012", products)
        self.assertNotIn("NET-001", products)

    def test_filters_reports_and_csv(self):
        self.login("admin")
        path = self.prepare_order(qty="8")
        data = self.delivery(path, qty_1="8", price_1="12.50")
        data.update(invoice_no="=1+1", remarks="Kabel, baru")
        self.client.post(path, data=self.preview(path, data))
        self.assertIn("Kabel, baru", self.client.get("/transactions?type=IN&product=1&user=1&supplier=1").text)
        self.assertNotIn("Kabel, baru", self.client.get("/transactions?type=OUT").text)
        self.assertIn("Tiada pergerakan", self.client.get("/dashboard?akhir=1999-12-31").text)
        self.assertIn("RM100.00", self.client.get("/dashboard?akhir=1999-12-31").text)
        self.assertEqual(self.client.get("/reports?mula=2026-02-30").status_code, 400)
        for kind in ["bulanan", "stok", "transaksi"]:
            response = self.client.get("/reports?csv=" + kind)
            self.assertEqual(response.mimetype, "text/csv")
            report = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
            self.assertEqual(len(report), 2)
        self.assertEqual(report[1][10], "'=1+1")
        self.assertIn("Kabel, baru", report[1])
