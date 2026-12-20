"""Admin forms. Products never accept a stock balance from the browser."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from mysql.connector import IntegrityError
from werkzeug.security import generate_password_hash

from common import ROLES, categories, email_field, field, integer, roles_required
from db import connection, one, rows, write

catalog = Blueprint("catalog", __name__)
admin = roles_required("ADMIN")
SEED = "seed@stockwise.invalid"


def active():
    return request.form.get("active") == "1"


def save(message, endpoint):
    connection().commit()
    flash(message, "success")
    return redirect(url_for(endpoint))


@catalog.route("/products/new", methods=["GET", "POST"])
@catalog.route("/products/<int:item_id>/edit", methods=["GET", "POST"])
@admin
def product_form(item_id=None):
    product = one("SELECT * FROM products WHERE product_id=%s", (item_id,)) if item_id else {}
    if product is None or item_id == 0:
        abort(404)
    error = None
    if request.method == "POST":
        try:
            sku = product.get("sku") or field("sku", "SKU", 30).upper()
            name = field("product_name", "nama produk", 150)
            category = integer("category_id", "Kategori")
            if not one("SELECT category_id FROM categories WHERE category_id=%s", (category,)):
                raise ValueError("Pilih kategori yang sah.")
            level = integer("reorder_level", "Paras pesanan semula", 0)
            values = (name, category, level, active())
            if item_id:
                write("""UPDATE products SET product_name=%s, category_id=%s,
                         reorder_level=%s, is_active=%s WHERE product_id=%s""", (*values, item_id))
            else:
                write("""INSERT INTO products(product_name,category_id,reorder_level,is_active,sku)
                         VALUES (%s,%s,%s,%s,%s)""", (*values, sku))
            return save(f"{sku} disimpan.", "products")
        except IntegrityError:
            connection().rollback()
            error = "SKU sudah digunakan. Semak produk aktif dan arkib."
        except ValueError as exc:
            error = str(exc)
    return render_template("edit.html", kind="product", item=product, categories=categories(), error=error)


@catalog.get("/suppliers")
@admin
def suppliers():
    keyword = request.args.get("q", "").strip()
    listing = rows("""
        SELECT s.*, COUNT(m.movement_id) AS deliveries, MAX(m.movement_date) AS last_delivery
        FROM suppliers s LEFT JOIN stock_movements m
        ON m.supplier_id=s.supplier_id AND m.movement_type='IN'
        WHERE LOCATE(%s,s.name)>0 OR LOCATE(%s,COALESCE(s.email,''))>0
        GROUP BY s.supplier_id ORDER BY s.is_active DESC, s.name
    """, (keyword, keyword))
    return render_template("suppliers.html", suppliers=listing, q=keyword)


@catalog.route("/suppliers/new", methods=["GET", "POST"])
@catalog.route("/suppliers/<int:item_id>/edit", methods=["GET", "POST"])
@admin
def supplier_form(item_id=None):
    supplier = one("SELECT * FROM suppliers WHERE supplier_id=%s", (item_id,)) if item_id else {}
    if supplier is None or item_id == 0:
        abort(404)
    error = None
    if request.method == "POST":
        try:
            values = (field("name", "nama pembekal", 150), field("phone", "telefon", 30, False),
                      email_field(False), field("address", "alamat", 255, False), active())
            if item_id:
                write("""UPDATE suppliers SET name=%s,phone=%s,email=%s,address=%s,is_active=%s
                         WHERE supplier_id=%s""", (*values, item_id))
            else:
                write("INSERT INTO suppliers(name,phone,email,address,is_active) VALUES (%s,%s,%s,%s,%s)", values)
            return save("Pembekal disimpan.", "catalog.suppliers")
        except ValueError as exc:
            error = str(exc)
    return render_template("edit.html", kind="supplier", item=supplier, error=error)


@catalog.get("/users")
@admin
def users():
    listing = rows("""SELECT user_id,name,email,role,is_active FROM users
                      WHERE email<>%s ORDER BY is_active DESC,name""", (SEED,))
    return render_template("users.html", users=listing)


@catalog.route("/users/new", methods=["GET", "POST"])
@catalog.route("/users/<int:item_id>/edit", methods=["GET", "POST"])
@admin
def user_form(item_id=None):
    user = {}
    if item_id is not None:
        user = one("""SELECT user_id,name,email,role,is_active FROM users
                      WHERE user_id=%s AND email<>%s""", (item_id, SEED))
        if not user:
            abort(404)
    error = None
    if request.method == "POST":
        try:
            name = field("name", "nama", 150)
            email = email_field()
            role = request.form.get("role")
            password = request.form.get("password", "")
            if role not in ROLES or email == SEED:
                raise ValueError("Semak peranan dan e-mel.")
            if (not item_id or password) and not 12 <= len(password) <= 128:
                raise ValueError("Kata laluan perlu mengandungi 12 hingga 128 aksara.")
            if item_id == g.user["user_id"] and (role != "ADMIN" or not active()):
                raise ValueError("Kekalkan akses Admin aktif untuk akaun sendiri.")
            values = (name, email, role, active())
            if item_id:
                write("""UPDATE users SET name=%s,email=%s,role=%s,is_active=%s
                         WHERE user_id=%s""", (*values, item_id))
                if password:
                    write("UPDATE users SET password_hash=%s WHERE user_id=%s",
                          (generate_password_hash(password), item_id))
                if password or not active():
                    write("DELETE FROM user_sessions WHERE user_id=%s", (item_id,))
            else:
                write("""INSERT INTO users(name,email,role,is_active,password_hash)
                         VALUES (%s,%s,%s,%s,%s)""", (*values, generate_password_hash(password)))
            return save("Akaun disimpan.", "catalog.users")
        except IntegrityError:
            connection().rollback()
            error = "E-mel ini sudah digunakan."
        except ValueError as exc:
            error = str(exc)
    return render_template("edit.html", kind="user", item=user, error=error)
