"""One connection per Flask request. Writes commit only on explicit success."""
import mysql.connector
from flask import current_app, g


def connection():
    if "db" not in g:
        g.db = mysql.connector.connect(**current_app.config["MYSQL"], connection_timeout=6,
                                       time_zone="+08:00", charset="utf8mb4")
    return g.db


def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        try:
            db.rollback()
        finally:
            db.close()


def rows(sql, params=()):
    with connection().cursor(dictionary=True) as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def one(sql, params=()):
    result = rows(sql, params)
    return result[0] if result else None


def write(sql, params=()):
    with connection().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid
