"""Back up the local demo and verify a restore in a disposable schema."""
import subprocess
from datetime import datetime
from uuid import uuid4

from run import ADMIN_FILE, BIN, LOCAL, MYSQL, owner, start_database


def backup():
    if not (LOCAL / "ready").exists():
        raise RuntimeError("Jalankan run.cmd dahulu.")
    start_database()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder = LOCAL / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"stockwise-{stamp}.sql"
    options = [f"--defaults-file={ADMIN_FILE}", "--default-character-set=utf8mb4"]
    with owner() as db, db.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=%s AND table_name=%s",
                       ("stockwise_db", "user_sessions"))
        has_sessions = bool(cursor.fetchone()[0])
    with target.open("xb") as file:
        subprocess.run([str(BIN / "mysqldump.exe"), *options, "--single-transaction",
                        "--no-tablespaces", "--set-gtid-purged=OFF", "--skip-add-drop-table",
                        "stockwise_db"], stdout=file, check=True)
        if has_sessions:
            file.write(b"\n-- Sessions must be invalidated when the backup is restored.\n"
                       b"DELETE FROM user_sessions;\n")
    probe = "swrestore_" + uuid4().hex
    with owner() as db, db.cursor() as cursor:
        cursor.execute(f"CREATE DATABASE {probe} CHARACTER SET utf8mb4")
        try:
            with target.open("rb") as file:
                subprocess.run([str(MYSQL), *options, probe], stdin=file, check=True)
            cursor.execute(f"USE {probe}")
            tables = ["categories", "products", "users", "suppliers", "stock_movements",
                      "quotations", "quotation_offers"]
            cursor.execute("SHOW TABLES")
            purchasing = "purchase_requests" in {r[0] for r in cursor.fetchall()}
            if purchasing:
                tables += ["purchase_requests", "request_items", "vendor_quotes", "vendor_prices",
                           "purchase_orders", "order_items", "goods_receipts", "receipt_movements",
                           "purchase_events"]
            cursor.execute("SHOW TABLES LIKE 'stock_counts'")
            if cursor.fetchone():
                tables += ["stock_counts", "stock_count_items", "stock_count_events"]
            cursor.execute("SHOW TABLES LIKE 'user_sessions'")
            if cursor.fetchone():
                tables += ["user_sessions"]
            for table in tables:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                print(table, cursor.fetchone()[0])
            cursor.execute("""
                SELECT p.product_id FROM products p
                LEFT JOIN stock_movements m ON p.product_id=m.product_id
                GROUP BY p.product_id,p.current_stock
                HAVING p.current_stock <> COALESCE(SUM(IF(m.movement_type='IN',m.quantity,-m.quantity)),0)
            """)
            if cursor.fetchall():
                raise RuntimeError("Baki tidak sepadan dengan sejarah dalam salinan.")
            cursor.execute("""
                SELECT q.quote_id FROM quotations q
                LEFT JOIN stock_movements m ON m.quote_id=q.quote_id
                GROUP BY q.quote_id,q.received_qty
                HAVING q.received_qty <> COALESCE(SUM(m.quantity),0)
            """)
            if cursor.fetchall():
                raise RuntimeError("Kuantiti pesanan tidak sepadan dengan penerimaan dalam salinan.")
            if purchasing:
                cursor.execute("""
                    SELECT i.po_id,i.product_id FROM order_items i
                    LEFT JOIN goods_receipts g ON i.po_id=g.po_id
                    LEFT JOIN receipt_movements r ON g.grn_id=r.grn_id
                    LEFT JOIN stock_movements m ON m.movement_id=r.movement_id AND m.product_id=i.product_id
                    GROUP BY i.po_id,i.product_id,i.received_qty
                    HAVING i.received_qty <> COALESCE(SUM(m.quantity),0)
                """)
                if cursor.fetchall():
                    raise RuntimeError("Baki PO tidak sepadan dengan GRN dalam salinan.")
        finally:
            cursor.execute(f"DROP DATABASE {probe}")
    print("Pemulihan dan baki disahkan:", target)


if __name__ == "__main__":
    backup()
