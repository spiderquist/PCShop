"""Локальное учебное веб-приложение. Запуск: python app.py."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, urlencode
from http.cookies import SimpleCookie
from html import escape
import secrets
import sqlite3
from database import ROOT, DB_PATH, connect, catalog, authenticate, add_to_cart, checkout
from migrate import migrate

SESSIONS = {}
def e(value):
    return escape(str(value), quote=True)

def money(value):
    return f"{value:,}".replace(",", " ") + " ₽"

def options(rows, selected=""):
    return "".join(f'<option value="{r["id"]}" {"selected" if str(r["id"]) == str(selected) else ""}>{e(r["name"])}</option>' for r in rows)

def page(title, content, user=None, message="", error=False):
    nav = '<a href="/">Каталог</a>'
    account = '<a href="/login">Войти</a>'
    if user:
        if user["role"] == "customer":
            nav += '<a href="/cart">Корзина</a><a href="/orders">Мои заказы</a>'
        else:
            nav += '<a href="/orders">Заказы</a>'
            if user["role"] == "admin":
                nav += '<a href="/products">Управление товарами</a>'
        account = f'{e(user["name"])} · {e(user["role"])} <a href="/logout">Выйти</a>'
    notice = f'<div class="notice {"error" if error else ""}">{e(message)}</div>' if message else ""
    return f'''<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} — PC Shop</title><link rel="stylesheet" href="/style.css"></head>
    <body><header><a href="/"><strong>PC Shop</strong></a><nav>{nav}</nav><div class="account">{account}</div></header>
    <main>{notice}{content}</main><footer>PC Shop · Учебный проект</footer></body></html>'''

class Handler(BaseHTTPRequestHandler):
    def send_html(self, title, content, user=None, message="", error=False, status=200):
        body = page(title, content, user, message, error).encode()
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, path, message="", error=False, cookie=None):
        target = path + (("?" + urlencode({"message":message,"error":int(error)})) if message else "")
        self.send_response(303)
        self.send_header("Location",target)
        if cookie is not None:
            self.send_header("Set-Cookie",cookie)
        self.end_headers()

    def session_token(self):
        cookies = SimpleCookie(self.headers.get("Cookie",""))
        return cookies["session"].value if "session" in cookies else ""

    def current_user(self, db):
        user_id = SESSIONS.get(self.session_token())
        return db.execute("""SELECT u.*, r.name AS role FROM users u JOIN roles r
                             ON r.id=u.role_id WHERE u.id=?""",(user_id,)).fetchone()

    def allowed(self, user, roles):
        if not user:
            self.redirect("/login","Сначала войдите в аккаунт",True)
            return False
        if user["role"] not in roles:
            self.send_html("Нет доступа","<h1>Недостаточно прав</h1><a href='/'>В каталог</a>",user,status=403)
            return False
        return True

    def do_GET(self):
        url = urlparse(self.path)
        q = {k:v[0] for k,v in parse_qs(url.query).items()}
        if url.path == "/style.css":
            self.send_response(200)
            self.send_header("Content-Type","text/css")
            self.end_headers()
            self.wfile.write((ROOT/"style.css").read_bytes())
            return
        with connect() as db:
            user = self.current_user(db)
            message,error = q.get("message",""),q.get("error")=="1"
            if url.path == "/login":
                self.send_html("Вход",'''<div class="panel login"><h1>Вход в аккаунт</h1>
                  <form method="post" action="/login"><label>Электронная почта<input name="email" type="email" required></label>
                  <label>Пароль<input name="password" type="password" required></label><button>Войти</button></form></div>''',user,message,error)
            elif url.path == "/logout":
                SESSIONS.pop(self.session_token(),None)
                self.redirect("/",cookie="session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")
            elif url.path == "/":
                search,category,sort = q.get("search",""),q.get("category",""),q.get("sort","name")
                categories = db.execute("SELECT * FROM categories ORDER BY name").fetchall()
                products = catalog(db,search,category,sort)
                sort_options = "".join(f'<option value="{v}" {"selected" if sort==v else ""}>{label}</option>' for v,label in [("name","По названию"),("cheap","Сначала дешевле"),("expensive","Сначала дороже")])
                content = f'''<h1>Компьютерные комплектующие</h1><form class="panel filters" method="get">
                 <label>Поиск<input name="search" value="{e(search)}" placeholder="Например, RTX"></label>
                 <label>Категория<select name="category"><option value="">Все категории</option>{options(categories,category)}</select></label>
                 <label>Сортировка<select name="sort">{sort_options}</select></label><button>Применить</button><a href="/">Сбросить</a></form>
                 <p class="muted">Найдено товаров: {len(products)}</p><div class="cards">'''
                for p in products:
                    if user and user["role"]=="customer":
                        action = f'<form method="post" action="/cart/add"><input type="hidden" name="id" value="{p["id"]}"><input type="number" aria-label="Количество" name="quantity" min="1" value="1"><button>В корзину</button></form>'
                    else:
                        action = '<a href="/login">Войти для покупки</a>' if not user else ""
                    content += f'<article class="product"><span class="tag">{e(p["category"])} · {e(p["brand"])}</span><h2>{e(p["name"])}</h2><p class="price">{money(p["price"])}</p><span class="muted">На складе: {p["stock"]} шт.</span>{action}</article>'
                self.send_html("Каталог",content+"</div>",user,message,error)
            elif url.path == "/cart":
                if not self.allowed(user,["customer"]): return
                items = db.execute("""SELECT c.*, p.name, p.price FROM cart_items c JOIN products p
                                      ON p.id=c.product_id WHERE c.user_id=?""",(user["id"],)).fetchall()
                rows = "".join(f'<tr><td>{e(i["name"])}</td><td>{money(i["price"])}</td><td>{i["quantity"]}</td><td>{money(i["price"]*i["quantity"])}</td><td><form method="post" action="/cart/remove"><input type="hidden" name="id" value="{i["product_id"]}"><button class="secondary">Удалить</button></form></td></tr>' for i in items)
                total = sum(i["price"]*i["quantity"] for i in items)
                self.send_html("Корзина",f'<h1>Корзина</h1><div class="panel scroll"><table><tr><th>Товар</th><th>Цена</th><th>Количество</th><th>Сумма</th><th></th></tr>{rows}</table><p class="total">Итого: {money(total)}</p><form method="post" action="/checkout"><button>Оформить заказ</button></form></div>',user,message,error)
            elif url.path == "/orders":
                if not self.allowed(user,["customer","admin","manager"]): return
                sql = """SELECT o.*, u.name AS customer, s.name AS status FROM orders o
                         JOIN users u ON u.id=o.user_id JOIN order_statuses s ON s.id=o.status_id"""
                params = ()
                if user["role"]=="customer":
                    sql += " WHERE o.user_id=?"
                    params = (user["id"],)
                orders = db.execute(sql+" ORDER BY o.id DESC",params).fetchall()
                statuses = db.execute("SELECT * FROM order_statuses").fetchall()
                rows = ""
                for o in orders:
                    items = db.execute("""SELECT i.*, p.name FROM order_items i JOIN products p
                                          ON p.id=i.product_id WHERE order_id=?""",(o["id"],)).fetchall()
                    names = "<br>".join(f'{e(i["name"])} × {i["quantity"]}' for i in items)
                    total = sum(i["quantity"]*i["unit_price"] for i in items)
                    edit = ""
                    if user["role"] != "customer":
                        edit = f'<form method="post" action="/orders/status"><input type="hidden" name="id" value="{o["id"]}"><select name="status">{options(statuses,o["status_id"])}</select><button>Сохранить</button></form>'
                    rows += f'<tr><td>#{o["id"]}<br>{e(o["created_at"])}</td><td>{e(o["customer"])}</td><td>{names}</td><td>{money(total)}</td><td>{e(o["status"])}{edit}</td></tr>'
                self.send_html("Заказы",f'<h1>Заказы</h1><div class="panel scroll"><table><tr><th>Заказ</th><th>Клиент</th><th>Состав</th><th>Сумма</th><th>Статус</th></tr>{rows}</table></div>',user,message,error)
            elif url.path == "/products":
                if not self.allowed(user,["admin"]): return
                rows = "".join(f'<tr><td>{e(p["name"])}</td><td>{e(p["category"])}</td><td>{money(p["price"])}</td><td>{p["stock"]}</td><td><a href="/products/edit?id={p["id"]}">Редактировать</a></td></tr>' for p in catalog(db))
                self.send_html("Товары",f'<h1>Управление товарами</h1><p><a class="button" href="/products/edit">Добавить товар</a></p><div class="panel scroll"><table><tr><th>Название</th><th>Категория</th><th>Цена</th><th>Остаток</th><th></th></tr>{rows}</table></div>',user,message,error)
            elif url.path == "/products/edit":
                if not self.allowed(user,["admin"]): return
                pid = q.get("id","")
                p = db.execute("SELECT * FROM products WHERE id=?",(pid,)).fetchone() if pid else None
                if pid and not p:
                    self.send_html("Ошибка","<h1>Товар не найден</h1>",user,status=404); return
                p = p or dict(id="",name="",price="",stock="",category_id="",brand_id="")
                categories = options(db.execute("SELECT * FROM categories").fetchall(),p["category_id"])
                brands = options(db.execute("SELECT * FROM brands").fetchall(),p["brand_id"])
                self.send_html("Редактор товара",f'''<h1>{"Редактирование" if pid else "Добавление"} товара</h1><div class="panel">
                  <form class="editform" method="post" action="/products/save"><input type="hidden" name="id" value="{p["id"]}">
                  <label>Название<input name="name" required value="{e(p["name"])}"></label><label>Категория<select name="category">{categories}</select></label>
                  <label>Бренд<select name="brand">{brands}</select></label><label>Цена (руб.)<input type="number" name="price" value="{p["price"]}" required min="1"></label>
                  <label>Количество<input type="number" name="stock" value="{p["stock"]}" required min="0"></label><button>Сохранить товар</button><a href="/products">Отмена</a></form></div>''',user,message,error)
            else:
                self.send_html("Не найдено","<h1>Страница не найдена</h1>",user,status=404)

    def do_POST(self):
        path = urlparse(self.path).path
        form = {k:v[0] for k,v in parse_qs(self.rfile.read(int(self.headers.get("Content-Length",0))).decode(),keep_blank_values=True).items()}
        return_path = "/"
        try:
            with connect() as db:
                user = self.current_user(db)
                if path == "/login":
                    user = authenticate(db,form.get("email",""),form.get("password",""))
                    if not user:
                        self.redirect("/login","Неверная почта или пароль",True); return
                    SESSIONS.pop(self.session_token(),None)
                    token = secrets.token_urlsafe(32)
                    SESSIONS[token] = user["id"]
                    self.redirect("/","Вы успешно вошли",cookie=f"session={token}; Path=/; HttpOnly; SameSite=Lax"); return
                if path in ("/cart/add","/cart/remove","/checkout"):
                    if not self.allowed(user,["customer"]): return
                    if path == "/cart/add":
                        add_to_cart(db,user["id"],int(form["id"]),int(form["quantity"]))
                        msg = "Товар добавлен в корзину"
                    elif path == "/cart/remove":
                        return_path = "/cart"
                        db.execute("DELETE FROM cart_items WHERE user_id=? AND product_id=?",(user["id"],form["id"]))
                        msg = "Товар удалён"
                    else:
                        return_path = "/cart"
                        order_id = checkout(db,user["id"])
                        return_path = "/orders"
                        msg = f"Заказ #{order_id} оформлен"
                elif path == "/orders/status":
                    return_path = "/orders"
                    if not self.allowed(user,["manager","admin"]): return
                    result = db.execute("UPDATE orders SET status_id=? WHERE id=?",(form["status"],form["id"]))
                    if not result.rowcount: raise ValueError("Заказ не найден")
                    msg = "Статус заказа обновлён"
                elif path == "/products/save":
                    return_path = "/products"
                    if not self.allowed(user,["admin"]): return
                    name = form["name"].strip()
                    price,stock = int(form["price"]),int(form["stock"])
                    if not name or price<=0 or stock<0:
                        raise ValueError("Заполните название, корректную цену и остаток")
                    data = (name,form["category"],form["brand"],price,stock)
                    if form["id"]:
                        result = db.execute("UPDATE products SET name=?,category_id=?,brand_id=?,price=?,stock=? WHERE id=?",data+(form["id"],))
                        if not result.rowcount: raise ValueError("Товар не найден")
                    else:
                        db.execute("INSERT INTO products(name,category_id,brand_id,price,stock) VALUES(?,?,?,?,?)",data)
                    msg = "Товар сохранён"
                else:
                    self.send_html("Не найдено","<h1>Неизвестная операция</h1>",user,status=404); return
            # Выход из with сохраняет изменения. При исключении выполняется откат.
            self.redirect(return_path,msg)
        except (ValueError, KeyError) as error:
            self.redirect(return_path,str(error) if isinstance(error,ValueError) else "Не заполнены обязательные поля",True)
        except sqlite3.IntegrityError:
            self.redirect(return_path,"Нарушение ограничений базы данных: проверьте уникальность и значения",True)
        except sqlite3.Error:
            self.redirect(return_path,"Не удалось выполнить операцию с базой данных",True)

if __name__ == "__main__":
    if not DB_PATH.exists():
        migrate()
    print("Откройте http://127.0.0.1:8000 (Ctrl+C для остановки)")
    ThreadingHTTPServer(("127.0.0.1",8000),Handler).serve_forever()
