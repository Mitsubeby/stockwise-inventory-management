from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import wraps
import re
from urllib.parse import urlencode

from flask import abort, g, request, url_for

from db import rows

ROLES = {"ADMIN": "Admin", "STAFF": "Staff", "MANAGER": "Manager"}
MAX_UNITS = 4294967295


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        def checked(*args, **kwargs):
            if g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return checked
    return decorator


def categories():
    return rows("SELECT category_id, category_name FROM categories ORDER BY category_name")


def field(key, label, limit, required=True):
    value = request.form.get(key, "").strip()
    if required and not value:
        raise ValueError(f"Isi {label}.")
    if len(value) > limit:
        raise ValueError(f"{label.capitalize()} maksimum {limit} aksara.")
    return value


def email_field(required=True):
    email = field("email", "e-mel", 254, required).lower()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Semak alamat e-mel.")
    return email


def integer(key, label, minimum=1):
    value = request.form.get(key, "")
    if not re.fullmatch(r"[0-9]{1,10}", value) or not minimum <= int(value) <= MAX_UNITS:
        raise ValueError(f"{label} mesti nombor bulat antara {minimum} dan {MAX_UNITS}.")
    return int(value)


def price_field(key, label="harga seunit"):
    value = field(key, label, 13)
    if not re.fullmatch(r"[0-9]{1,10}(\.[0-9]{1,2})?", value) or Decimal(value) <= 0:
        raise ValueError(f"{label.capitalize()} mesti melebihi sifar, dengan maksimum dua tempat perpuluhan.")
    return Decimal(value)


def query_id(key):
    value = request.args.get(key, "")
    if not value:
        return None
    if not re.fullmatch(r"[0-9]{1,10}", value) or not 0 < int(value) <= MAX_UNITS:
        abort(400)
    return int(value)


class Pagination:
    size = 10

    def __init__(self, total):
        self.total = total
        self.pages = max(1, (total + self.size - 1) // self.size)
        self.page = min(query_id("page") or 1, self.pages)
        self.offset = (self.page - 1) * self.size
        self.end = min(self.offset + self.size, total)
        # Keep the first and last pages reachable even in a long history.
        self.numbers = sorted({1, self.pages, *self.window(5)})
        self.mobile_numbers = self.window(3)

    def window(self, count):
        start = max(1, min(self.page - count // 2, self.pages - count + 1))
        return range(start, min(start + count, self.pages + 1))

    def url(self, page):
        params = {key: value for key, value in request.args.items() if key != "page" and value}
        if page > 1:
            params["page"] = page
        path = url_for(request.endpoint)
        return path + "?" + urlencode(params) if params else path


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def date_range(default_start=None, default_end=None):
    def read(key, fallback):
        raw = request.args.get(key)
        if raw is None:
            return fallback
        if not raw:
            return None
        try:
            result = date.fromisoformat(raw)
        except ValueError:
            abort(400)
        if not 1000 <= result.year <= 9998:
            abort(400)
        return result
    start = read("mula", default_start)
    end = read("akhir", default_end)
    if start and end and end < start:
        abort(400, "Tarikh akhir perlu sama atau selepas tarikh mula.")
    return start, end


def date_filters(start, end):
    clauses, params = [], []
    if start:
        clauses.append("m.movement_date >= %s")
        params.append(start)
    if end:
        clauses.append("m.movement_date < %s")
        params.append(end + timedelta(days=1))
    return clauses, params
