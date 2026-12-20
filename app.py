import hmac
import hashlib
import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import dotenv_values
from flask import Flask, abort, g, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFError, CSRFProtect
from mysql.connector import Error as DatabaseError
from werkzeug.security import check_password_hash

from common import ROLES, Pagination, categories, query_id
from db import close_db, connection, one, rows, write
from catalog import catalog
from adjustments import adjustments
from inventory import inventory
from procurement import procurement
from purchasing import purchasing
from receiving import receiving
from reports import reports

app = Flask(__name__)
root = Path(app.root_path)
local_env = root / ".stockwise" / "local.env"
demo = local_env.exists() and os.getenv("STOCKWISE_MODE") != "original"
config = dotenv_values(local_env) if demo else {**dotenv_values(root / ".env"), **os.environ}
app.config.update(
    SECRET_KEY=config["FLASK_SECRET_KEY"],
    MODE="demo" if demo else "original",
    MYSQL=dict(host=config["DB_HOST"], port=int(config["DB_PORT"]), database=config["DB_NAME"],
               user=config["DB_USER"], password=config["DB_PASSWORD"]),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_NAME="stockwise_demo" if demo else "stockwise",
    MAX_CONTENT_LENGTH=64 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)
if not app.secret_key:
    raise RuntimeError("Tetapkan FLASK_SECRET_KEY dahulu.")

app.teardown_appcontext(close_db)
app.register_blueprint(catalog)
app.register_blueprint(adjustments)
app.register_blueprint(inventory)
app.register_blueprint(procurement)
app.register_blueprint(purchasing)
app.register_blueprint(receiving)
app.register_blueprint(reports)
app.jinja_env.globals.update(roles=ROLES, demo=demo)
app.jinja_env.filters["rm"] = lambda value: f"RM{value:,.2f}"
app.jinja_env.filters["number"] = lambda value: f"{value:,}"


def session_tag(user):
    # Changing a password invalidates old sessions without exposing its hash.
    return hmac.digest(app.secret_key.encode(), user["password_hash"].encode(), "sha256").hex()


def session_id(token):
    if not isinstance(token, str) or len(token) != 64 or any(c not in "0123456789abcdef" for c in token):
        return None
    return hashlib.sha256(token.encode("ascii")).hexdigest()


@app.before_request
def load_user():
    g.user = None
    if request.endpoint in (None, "static"):
        return
    token_id = session_id(session.get("session_token"))
    if "user_id" in session and token_id:
        lock = " FOR SHARE" if request.method == "POST" else ""
        user = one("""
            SELECT u.user_id, u.name, u.role, u.password_hash FROM users u
            JOIN user_sessions s ON s.user_id=u.user_id
            WHERE u.user_id=%s AND u.is_active=TRUE AND s.session_id=%s
              AND s.expires_at>UTC_TIMESTAMP()
        """ + lock, (session["user_id"], token_id))
        if user and hmac.compare_digest(session_tag(user), session.get("tag", "")):
            user.pop("password_hash")
            g.user = user
        else:
            session.clear()
    if not g.user and request.endpoint not in ("login", "home", "logout", "siapa_saya"):
        if request.method == "GET":
            return redirect(url_for("login"))
        abort(401)


csrf = CSRFProtect(app)


@app.after_request
def protect(response):
    response.headers["X-StockWise"] = app.config["MODE"]
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
        "form-action 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
    )
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def home():
    return redirect(url_for("reports.dashboard" if g.user else "login"))


@app.get("/siapa-saya")
def siapa_saya():
    if not g.user:
        return "Belum log masuk.", 401
    return f"ID pengguna yang sedang log masuk: {g.user['user_id']}"


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if g.user:
            return redirect(url_for("reports.dashboard"))
        return render_template("login.html")
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    user = one("""
        SELECT user_id, password_hash, is_active FROM users WHERE email=%s
    """, (email,))
    if user and user["is_active"] and check_password_hash(user["password_hash"], password):
        token = secrets.token_hex(32)
        write("DELETE FROM user_sessions WHERE user_id=%s AND expires_at<=UTC_TIMESTAMP()", (user["user_id"],))
        write("""INSERT INTO user_sessions(session_id,user_id,expires_at)
                 VALUES (%s,%s,DATE_ADD(UTC_TIMESTAMP(), INTERVAL 8 HOUR))""",
              (session_id(token), user["user_id"]))
        connection().commit()
        session.clear()
        session.permanent = True
        session["user_id"] = user["user_id"]
        session["tag"] = session_tag(user)
        session["session_token"] = token
        return redirect(url_for("reports.dashboard"))
    return render_template("login.html", error="Log masuk gagal. Semak e-mel atau kata laluan."), 401


@app.post("/logout")
def logout():
    token_id = session_id(session.get("session_token"))
    if token_id:
        write("DELETE FROM user_sessions WHERE session_id=%s", (token_id,))
        connection().commit()
    session.clear()
    return redirect(url_for("login"))


@app.get("/products")
def products():
    keyword = request.args.get("q", "").strip()
    category = query_id("category")
    status = request.args.get("status", "")
    filters = {
        "": "p.is_active=TRUE",
        "rendah": "p.is_active=TRUE AND p.current_stock BETWEEN 1 AND p.reorder_level",
        "habis": "p.is_active=TRUE AND p.current_stock=0",
        "cukup": "p.is_active=TRUE AND p.current_stock>p.reorder_level",
        "arkib": "p.is_active=FALSE",
    }
    if status not in filters or (status == "arkib" and g.user["role"] != "ADMIN"):
        abort(400)
    clauses = [filters[status]]
    params = []
    if category:
        clauses.append("p.category_id=%s")
        params.append(category)
    if keyword:
        clauses.append("(LOCATE(%s,p.sku)>0 OR LOCATE(%s,p.product_name)>0)")
        params.extend([keyword, keyword])
    scope = """
        FROM products p JOIN categories c ON c.category_id=p.category_id WHERE
    """ + " AND ".join(clauses)
    totals = one("SELECT COUNT(*) AS total, COALESCE(SUM(p.current_stock),0) AS units" + scope, params)
    pager = Pagination(totals["total"])
    listing = rows("SELECT p.*, c.category_name" + scope + " ORDER BY p.product_id LIMIT %s OFFSET %s",
                   [*params, pager.size, pager.offset])
    return render_template("products.html", products=listing, categories=categories(), pager=pager,
                           units=totals["units"], q=keyword, category=category, status=status)


@app.errorhandler(CSRFError)
def invalid_token(error):
    return render_template("error.html", code=400, message="Sesi borang tamat. Buka semula halaman dan cuba lagi."), 400


@app.errorhandler(DatabaseError)
def database_error(error):
    app.logger.error("MySQL error %s on %s", error.errno, request.endpoint)
    return render_template("error.html", code=503, message="Sambungan atau operasi MySQL gagal. Semak sejarah sebelum cuba lagi."), 503


@app.errorhandler(400)
@app.errorhandler(401)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
def display_error(error):
    messages = {400: "Semak pilihan dan julat tarikh.", 401: "Sila log masuk semula.",
                403: "Peranan akaun ini tiada akses ke halaman tersebut.",
                404: "Halaman atau rekod tidak dijumpai.", 413: "Saiz borang terlalu besar.",
                409: "Rekod sudah berubah atau tindakan ini belum dibenarkan. Buka semula PR atau pesanan terkini."}
    return render_template("error.html", code=error.code, message=messages[error.code]), error.code
