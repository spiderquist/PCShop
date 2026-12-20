"""Создание схемы и перенос исходных данных из CSV."""
import csv
import argparse
from contextlib import closing
from database import ROOT, DB_PATH, connect, hash_password

def get_id(db, table, name):
    # Название таблицы задаётся только самим разработчиком.
    db.execute(f"INSERT OR IGNORE INTO {table}(name) VALUES(?)", (name,))
    return db.execute(f"SELECT id FROM {table} WHERE name=?", (name,)).fetchone()[0]

def migrate(path=DB_PATH):
    if path.exists():
        raise FileExistsError("База уже существует. Для пересоздания используйте --reset.")
    with closing(connect(path)) as db, db:
        db.executescript((ROOT / "migrations/001_schema.sql").read_text(encoding="utf-8"))
        roles = {r: get_id(db, "roles", r) for r in ("customer","manager","admin")}
        for status in ("Новый","В обработке","Завершён","Отменён"):
            get_id(db, "order_statuses", status)
        password = hash_password("demo123")
        for role, name in (("admin","Администратор"),("manager","Менеджер")):
            db.execute("INSERT INTO users(name,email,password_hash,role_id) VALUES(?,?,?,?)",
                       (name,role+"@example.com",password,roles[role]))
        with (ROOT/"data/raw_orders.csv").open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                db.execute("INSERT OR IGNORE INTO users(name,email,password_hash,role_id) VALUES(?,?,?,?)",
                           (row["customer"],row["email"],password,roles["customer"]))
                user_id = db.execute("SELECT id FROM users WHERE email=?",(row["email"],)).fetchone()[0]
                category_id = get_id(db,"categories",row["category"])
                brand_id = get_id(db,"brands",row["brand"])
                status_id = get_id(db,"order_statuses",row["status"])
                db.execute("INSERT OR IGNORE INTO products(name,category_id,brand_id,price,stock) VALUES(?,?,?,?,?)",
                           (row["product"],category_id,brand_id,int(row["price"]),int(row["stock"])))
                product_id = db.execute("SELECT id FROM products WHERE name=?",(row["product"],)).fetchone()[0]
                db.execute("INSERT OR IGNORE INTO orders(id,user_id,status_id,created_at) VALUES(?,?,?,?)",
                           (row["order_no"],user_id,status_id,row["date"]))
                db.execute("INSERT OR IGNORE INTO order_items VALUES(?,?,?,?)",
                           (row["order_no"],product_id,row["quantity"],row["price"]))
        print("Миграция завершена. Количество записей:")
        for table in ("roles","users","categories","brands","products","order_statuses","orders","order_items","cart_items"):
            print(f"{table}: {db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset",action="store_true",help="Удалить учебную базу и создать заново")
    args = parser.parse_args()
    if args.reset:
        DB_PATH.unlink(missing_ok=True)
    migrate()
