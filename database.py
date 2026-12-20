import sqlite3
import hashlib
import secrets
from pathlib import Path

ROOT = Path(__file__).parent
DB_PATH = ROOT / "shop.db"

def connect(path=None):
    db = sqlite3.connect(path or DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120000).hex()
    return salt + "$" + digest

def verify_password(password, stored):
    return secrets.compare_digest(hash_password(password, stored.split("$")[0]), stored)

def catalog(db, search="", category="", sort="name"):
    sql = """SELECT p.*, c.name AS category, b.name AS brand FROM products p
             JOIN categories c ON p.category_id=c.id JOIN brands b ON p.brand_id=b.id
             WHERE (p.name LIKE ? OR b.name LIKE ?)"""
    params = ["%" + search + "%"] * 2
    if category:
        sql += " AND p.category_id=?"
        params.append(category)
    orders = {"name":"p.name", "cheap":"p.price ASC", "expensive":"p.price DESC"}
    sql += " ORDER BY " + orders.get(sort, "p.name")
    return db.execute(sql, params).fetchall()

def authenticate(db, email, password):
    user = db.execute("""SELECT u.*, r.name AS role FROM users u
                         JOIN roles r ON r.id=u.role_id WHERE email=?""", (email.lower().strip(),)).fetchone()
    if user and verify_password(password, user["password_hash"]):
        return user
    return None

def add_to_cart(db, user_id, product_id, quantity):
    if quantity <= 0:
        raise ValueError("Количество должно быть положительным")
    product = db.execute("SELECT stock FROM products WHERE id=?", (product_id,)).fetchone()
    old = db.execute("SELECT quantity FROM cart_items WHERE user_id=? AND product_id=?",
                     (user_id, product_id)).fetchone()
    total = quantity + (old["quantity"] if old else 0)
    if not product or total > product["stock"]:
        raise ValueError("Недостаточно товара на складе")
    db.execute("""INSERT INTO cart_items VALUES(?,?,?) ON CONFLICT(user_id,product_id)
                  DO UPDATE SET quantity=excluded.quantity""", (user_id,product_id,total))

def checkout(db, user_id):
    # Вся операция выполняется в одной транзакции.
    db.execute("BEGIN IMMEDIATE")
    items = db.execute("""SELECT c.*, p.price, p.stock FROM cart_items c
                          JOIN products p ON p.id=c.product_id WHERE c.user_id=?""", (user_id,)).fetchall()
    if not items:
        raise ValueError("Корзина пуста")
    if any(i["quantity"] > i["stock"] for i in items):
        raise ValueError("Количество товара на складе изменилось")
    status = db.execute("SELECT id FROM order_statuses WHERE name='Новый'").fetchone()[0]
    order_id = db.execute("INSERT INTO orders(user_id,status_id) VALUES(?,?)",(user_id,status)).lastrowid
    for i in items:
        db.execute("INSERT INTO order_items VALUES(?,?,?,?)",(order_id,i["product_id"],i["quantity"],i["price"]))
        db.execute("UPDATE products SET stock=stock-? WHERE id=?",(i["quantity"],i["product_id"]))
    db.execute("DELETE FROM cart_items WHERE user_id=?",(user_id,))
    return order_id
