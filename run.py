"""Start StockWise and its private, persistent MySQL demo on Windows."""
import argparse
from contextlib import contextmanager
import os
import secrets
import socket
import subprocess
import time
import webbrowser
from pathlib import Path

import mysql.connector
from dotenv import dotenv_values
from werkzeug.security import generate_password_hash
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".stockwise"
DATA = LOCAL / "mysql"
DEMO_ENV = LOCAL / "local.env"
ADMIN_FILE = LOCAL / "owner.ini"
LOGINS = LOCAL / "akses-demo.txt"
PORT = 3384
BIN = Path(os.environ.get("STOCKWISE_MYSQL_BIN", r"C:\Program Files\MySQL\MySQL Server 8.4\bin"))
MYSQLD = BIN / "mysqld.exe"
MYSQL = BIN / "mysql.exe"
ROLES = {"ADMIN": "Aina Rahman", "STAFF": "Amir Hakim", "MANAGER": "Sara Lim"}


def write_private(path, content):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)


def credentials():
    if not LOCAL.exists():
        LOCAL.mkdir()
        account = subprocess.check_output(["whoami"], text=True).strip()
        subprocess.run(["icacls", str(LOCAL), "/inheritance:r", "/grant:r",
                        account + ":(OI)(CI)F"], check=True, stdout=subprocess.DEVNULL)
    if not ADMIN_FILE.exists():
        if DATA.exists():
            raise RuntimeError("Fail owner.ini diperlukan untuk pangkalan data sedia ada.")
        write_private(ADMIN_FILE, "[client]\nuser=root\nhost=127.0.0.1\nprotocol=TCP\n"
                      f"port={PORT}\npassword={secrets.token_hex(32)}\n")
    if not DEMO_ENV.exists() and (LOCAL / "ready").exists():
        raise RuntimeError("Konfigurasi .stockwise/local.env hilang. Pulihkan fail asal dahulu.")
    if not DEMO_ENV.exists():
        write_private(DEMO_ENV, f"DB_HOST=127.0.0.1\nDB_PORT={PORT}\nDB_NAME=stockwise_db\n"
                      f"DB_USER=stockwise_app\nDB_PASSWORD={secrets.token_hex(32)}\n"
                      f"FLASK_SECRET_KEY={secrets.token_hex(32)}\n")
    if not LOGINS.exists() and not (LOCAL / "ready").exists():
        lines = ["StockWise | Akaun demo tempatan", "Peranan    E-mel    Kata laluan", ""]
        for role in ROLES:
            lines.append(f"{role}    {role.lower()}@stockwise.test    {secrets.token_urlsafe(12)}")
        write_private(LOGINS, "\n".join(lines) + "\n")


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def owner():
    password = ADMIN_FILE.read_text().split("password=", 1)[1].strip()
    return mysql.connector.connect(host="127.0.0.1", port=PORT, user="root",
                                   password=password, connection_timeout=3, autocommit=True)


def start_database():
    if listening(PORT):
        with owner():
            return
    if not MYSQLD.exists():
        raise RuntimeError("Pasang MySQL Server 8.4 atau tetapkan STOCKWISE_MYSQL_BIN.")
    options = [str(MYSQLD), "--no-defaults", f"--basedir={BIN.parent}", f"--datadir={DATA}",
               "--mysqlx=OFF", "--secure-file-priv=NULL", "--innodb-buffer-pool-size=64M",
               "--max-connections=40", "--default-time-zone=+08:00",
               f"--log-error={LOCAL / 'mysql.log'}"]
    first = LOCAL / "first.sql"
    if not DATA.exists():
        print("Menyediakan data MySQL tempatan...", flush=True)
        secret = ADMIN_FILE.read_text().split("password=", 1)[1].strip()
        write_private(first, f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{secret}';\n")
        subprocess.run(options + ["--initialize-insecure"], check=True, cwd=LOCAL)
    if first.exists():
        options.append(f"--init-file={first}")
    server = subprocess.Popen(options + [f"--port={PORT}", "--bind-address=127.0.0.1"],
                              creationflags=subprocess.CREATE_NO_WINDOW, cwd=LOCAL,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    for _ in range(120):
        if server.poll() is not None:
            break
        if listening(PORT):
            with owner():
                first.unlink(missing_ok=True)
                return
        time.sleep(0.25)
    raise RuntimeError("MySQL gagal bermula. Semak .stockwise/mysql.log.")


def run_sql(name):
    with (ROOT / "data" / name).open("rb") as script:
        subprocess.run([str(MYSQL), f"--defaults-file={ADMIN_FILE}", "--default-character-set=utf8mb4",
                        "stockwise_db"], stdin=script, stdout=subprocess.DEVNULL, check=True)


@contextmanager
def setup_lock():
    # Serialise concurrent double-clicks before creating any credential files.
    import msvcrt
    path = ROOT / ".stockwise-start.lock"
    with path.open("a+b") as lock:
        for _ in range(120):
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("StockWise masih dalam proses permulaan.")
        try:
            yield
        finally:
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def setup():
    credentials()
    start_database()
    if (LOCAL / "ready").exists():
        if not (LOCAL / "ready-v5").exists():
            run_sql("schema.sql")
            run_sql("upgrade.sql")
            run_sql("permissions.sql")
            (LOCAL / "ready-v2").touch()
            (LOCAL / "ready-v3").touch()
            (LOCAL / "ready-v4").touch()
            (LOCAL / "ready-v5").touch()
        return
    config = dotenv_values(DEMO_ENV)
    with owner() as db, db.cursor() as cursor:
        cursor.execute("CREATE DATABASE IF NOT EXISTS stockwise_db CHARACTER SET utf8mb4")
        cursor.execute("USE stockwise_db")
        cursor.execute("CREATE USER IF NOT EXISTS 'stockwise_app'@'localhost' IDENTIFIED BY %s",
                       (config["DB_PASSWORD"],))
        run_sql("schema.sql")
        run_sql("permissions.sql")
        run_sql("seed_data.sql")
        for line in LOGINS.read_text().splitlines()[3:]:
            role, email, password = line.split()
            cursor.execute("""
                INSERT INTO users(name,email,password_hash,role) VALUES (%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE email = users.email
            """, (ROLES[role], email, generate_password_hash(password), role))
        for name in ("Rangkaian Maju", "Peralatan Sinar", "Bekalan Pejabat Utama"):
            cursor.execute("""
                INSERT INTO suppliers(name) SELECT %s WHERE NOT EXISTS
                (SELECT 1 FROM suppliers WHERE name=%s)
            """, (name, name))
        (LOCAL / "ready-v2").touch()
        (LOCAL / "ready-v3").touch()
        (LOCAL / "ready-v4").touch()
        (LOCAL / "ready-v5").touch()
        (LOCAL / "ready").touch()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup-only", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--original", action="store_true", help="Use the MySQL server specified by .env")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    if args.original:
        os.environ["STOCKWISE_MODE"] = "original"
    else:
        with setup_lock():
            setup()
        print(f"Akses demo: {LOGINS}", flush=True)
    if args.setup_only:
        return
    from app import app
    url = f"http://127.0.0.1:{args.port}/"
    if listening(args.port):
        import urllib.request
        try:
            with urllib.request.urlopen(url + "login", timeout=3) as response:
                if response.headers.get("X-StockWise") != app.config["MODE"]:
                    raise ValueError
        except (OSError, ValueError):
            raise RuntimeError("Port sedang digunakan. Cuba run.cmd --port 5050.") from None
        if not args.no_browser:
            webbrowser.open(url)
        return
    server = make_server("127.0.0.1", args.port, app, threaded=True)
    print(f"StockWise: {url}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
