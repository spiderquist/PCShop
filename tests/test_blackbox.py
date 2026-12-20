"""HTTP-тесты приложения. Перед запуском запустите app.py."""
import unittest
from urllib.request import build_opener, HTTPCookieProcessor
from urllib.parse import urlencode
from urllib.error import HTTPError

class TestHTTP(unittest.TestCase):
    def setUp(self):
        self.client = build_opener(HTTPCookieProcessor())
    def request(self,path,**data):
        body = urlencode(data).encode() if data else None
        with self.client.open("http://127.0.0.1:8000"+path,body) as response:
            return response.read().decode()
    def test_invalid_login(self):
        self.assertIn("Неверная почта или пароль",self.request("/login",email="customer@example.com",password="wrong"))
    def test_search(self):
        page = self.request("/?search=RTX")
        self.assertIn("RTX 5080",page)
        self.assertNotIn("Ryzen 7 9800X3D",page)
    def test_customer_denied_admin(self):
        self.request("/login",email="customer@example.com",password="demo123")
        with self.assertRaises(HTTPError) as error:
            self.request("/products")
        self.assertEqual(error.exception.code,403)
    def test_manager_orders(self):
        self.request("/login",email="manager@example.com",password="demo123")
        self.assertIn("Статус",self.request("/orders"))
if __name__ == "__main__":
    unittest.main()
