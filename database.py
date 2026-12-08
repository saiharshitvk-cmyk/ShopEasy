"""SQLite data layer for ShopEasy (users, products, cart, orders, coupons)."""
import hashlib
import hmac
import math
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime

DB_PATH = os.environ.get(
    "SHOPEASY_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "shopeasy.db"))


class StockError(Exception):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    salt TEXT NOT NULL,
    pw_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL,
    stock INTEGER NOT NULL,
    rating REAL NOT NULL,
    icon TEXT NOT NULL,
    description TEXT
);
CREATE TABLE IF NOT EXISTS cart(
    user_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    qty INTEGER NOT NULL,
    PRIMARY KEY(user_id, product_id),
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(product_id) REFERENCES products(id)
);
CREATE TABLE IF NOT EXISTS orders(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    subtotal REAL, discount REAL, shipping REAL, tax REAL, total REAL,
    payment_method TEXT,
    address TEXT,
    created_at TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS order_items(
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    name TEXT, price REAL, qty INTEGER,
    FOREIGN KEY(order_id) REFERENCES orders(id)
);
CREATE TABLE IF NOT EXISTS coupons(
    code TEXT PRIMARY KEY,
    percent INTEGER NOT NULL
);
"""

# name, category, price, stock, rating, icon, description
PRODUCTS = [
    ("Wireless Headphones", "Electronics", 2499, 14, 4.6, "🎧", "Over-ear Bluetooth headphones with active noise cancellation and 30-hour battery life."),
    ("Smart Watch", "Electronics", 3999, 0, 4.3, "⌚", "Fitness tracking, heart-rate monitor, sleep insights and 7-day battery."),
    ("Bluetooth Speaker", "Electronics", 1799, 22, 4.4, "🔊", "Portable waterproof speaker with deep bass and 12 hours of playtime."),
    ("Mechanical Keyboard", "Electronics", 3299, 9, 4.7, "⌨️", "Hot-swappable switches, RGB backlight and a solid aluminium frame."),
    ("Gaming Mouse", "Electronics", 1299, 30, 4.2, "🖱️", "Ergonomic 12,000 DPI mouse with programmable buttons."),
    ("Power Bank 20000mAh", "Electronics", 1499, 3, 4.5, "🔋", "Fast-charging power bank with dual USB-C ports. Only a few left!"),
    ("Denim Jacket", "Fashion", 2199, 11, 4.1, "🧥", "Classic fit denim jacket with a soft inner lining."),
    ("Running Sneakers", "Fashion", 2799, 18, 4.5, "👟", "Lightweight breathable sneakers with cushioned soles."),
    ("Polarized Sunglasses", "Fashion", 899, 40, 4.0, "🕶️", "UV400 polarized lenses in a durable matte frame."),
    ("Laptop Backpack", "Fashion", 1599, 16, 4.6, "🎒", "Water-resistant 25L backpack with padded laptop compartment."),
    ("Python Crash Course", "Books", 699, 25, 4.8, "📘", "A hands-on, project-based introduction to programming with Python."),
    ("Cybersecurity Handbook", "Books", 849, 12, 4.4, "📕", "Practical guide to threats, malware analysis and defensive security."),
    ("Atomic Habits", "Books", 499, 50, 4.9, "📗", "Tiny changes, remarkable results: build good habits and break bad ones."),
    ("LED Desk Lamp", "Home", 749, 20, 4.3, "💡", "Dimmable desk lamp with three colour modes and a USB charging port."),
    ("Ceramic Mug Set", "Home", 599, 35, 4.2, "☕", "Set of four hand-glazed ceramic mugs in sunset shades."),
    ("Indoor Money Plant", "Home", 399, 28, 4.6, "🪴", "Low-maintenance plant in a ceramic pot. Brightens up any desk."),
]
COUPONS = [("SUNSET10", 10), ("STUDENT15", 15), ("WELCOME20", 20)]


@contextmanager
def session():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    with session() as con:
        con.executescript(SCHEMA)
        if con.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            con.executemany(
                "INSERT INTO products(name,category,price,stock,rating,icon,description) "
                "VALUES(?,?,?,?,?,?,?)", PRODUCTS)
        if con.execute("SELECT COUNT(*) FROM coupons").fetchone()[0] == 0:
            con.executemany("INSERT INTO coupons VALUES(?,?)", COUPONS)
    if _scalar("SELECT COUNT(*) FROM users") == 0:
        create_user("demo", "Demo User", "demo@shopeasy.dev", "demo123")


def _scalar(sql, params=()):
    with session() as con:
        return con.execute(sql, params).fetchone()[0]


def _rows(sql, params=()):
    with session() as con:
        return con.execute(sql, params).fetchall()


# ---- users -----------------------------------------------------------------
def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()


def create_user(username, full_name, email, password):
    salt = secrets.token_hex(8)
    try:
        with session() as con:
            con.execute(
                "INSERT INTO users(username,full_name,email,salt,pw_hash,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (username.lower(), full_name, email, salt, _hash(password, salt),
                 datetime.now().strftime("%Y-%m-%d %H:%M")))
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    return True, "Account created."


def verify_user(username, password):
    rows = _rows("SELECT * FROM users WHERE username=?", (username.lower(),))
    if rows and hmac.compare_digest(rows[0]["pw_hash"], _hash(password, rows[0]["salt"])):
        return rows[0]
    return None


# ---- products --------------------------------------------------------------
_ORDER = {
    "Featured": "id",
    "Price: Low to High": "price ASC",
    "Price: High to Low": "price DESC",
    "Top Rated": "rating DESC",
    "Name A–Z": "name COLLATE NOCASE",
}
SORT_OPTIONS = list(_ORDER)


def get_products(search="", category="All", max_price=10 ** 9, sort="Featured"):
    sql = "SELECT * FROM products WHERE price <= ? AND name LIKE ?"
    params = [max_price, f"%{search}%"]
    if category and category != "All":
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY " + _ORDER.get(sort, "id")
    return _rows(sql, params)


def get_categories():
    return [r[0] for r in _rows("SELECT DISTINCT category FROM products ORDER BY category")]


def max_price():
    return int(math.ceil(_scalar("SELECT MAX(price) FROM products") / 100.0) * 100)


# ---- cart ------------------------------------------------------------------
def cart_get(uid):
    return _rows(
        "SELECT p.id, p.name, p.price, p.icon, p.stock, c.qty FROM cart c "
        "JOIN products p ON p.id = c.product_id WHERE c.user_id=? ORDER BY p.name", (uid,))


def cart_count(uid):
    return _scalar("SELECT COALESCE(SUM(qty),0) FROM cart WHERE user_id=?", (uid,))


def cart_add(uid, pid, qty=1):
    with session() as con:
        p = con.execute("SELECT name, stock FROM products WHERE id=?", (pid,)).fetchone()
        cur = con.execute("SELECT qty FROM cart WHERE user_id=? AND product_id=?",
                          (uid, pid)).fetchone()
        if (cur["qty"] if cur else 0) + qty > p["stock"]:
            return False, f"Only {p['stock']} of {p['name']} in stock."
        con.execute(
            "INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id, product_id) "
            "DO UPDATE SET qty = qty + excluded.qty", (uid, pid, qty))
    return True, f"Added {qty} × {p['name']} to cart."


def cart_set_qty(uid, pid, qty):
    with session() as con:
        stock = con.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0]
        if qty > stock:
            return False, f"Only {stock} in stock."
        con.execute("UPDATE cart SET qty=? WHERE user_id=? AND product_id=?", (qty, uid, pid))
    return True, ""


def cart_remove(uid, pid):
    with session() as con:
        con.execute("DELETE FROM cart WHERE user_id=? AND product_id=?", (uid, pid))


def cart_clear(uid):
    with session() as con:
        con.execute("DELETE FROM cart WHERE user_id=?", (uid,))


# ---- coupons / orders ------------------------------------------------------
def get_coupon(code):
    rows = _rows("SELECT * FROM coupons WHERE code=?", (code.upper(),))
    return rows[0] if rows else None


def place_order(uid, items, totals, method, address):
    """Atomically: check stock, create order + items, reduce stock, empty cart."""
    with session() as con:
        for it in items:
            row = con.execute("SELECT name, stock FROM products WHERE id=?",
                              (it["id"],)).fetchone()
            if row["stock"] < it["qty"]:
                raise StockError(f"Not enough stock for {row['name']}.")
        cur = con.execute(
            "INSERT INTO orders(user_id,subtotal,discount,shipping,tax,total,"
            "payment_method,address,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (uid, totals["subtotal"], totals["discount"], totals["shipping"], totals["tax"],
             totals["total"], method, address, datetime.now().strftime("%Y-%m-%d %H:%M")))
        oid = cur.lastrowid
        for it in items:
            con.execute("INSERT INTO order_items VALUES(?,?,?,?,?)",
                        (oid, it["id"], it["name"], it["price"], it["qty"]))
            con.execute("UPDATE products SET stock = stock - ? WHERE id=?",
                        (it["qty"], it["id"]))
        con.execute("DELETE FROM cart WHERE user_id=?", (uid,))
    return oid


def get_orders(uid):
    return _rows("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (uid,))


def get_order(oid):
    return _rows("SELECT * FROM orders WHERE id=?", (oid,))[0]


def get_order_items(oid):
    return _rows("SELECT * FROM order_items WHERE order_id=?", (oid,))
