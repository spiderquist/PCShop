import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from database import connect, authenticate, add_to_cart, catalog, checkout
from migrate import migrate

class TestShop(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        path = Path(self.temp.name) / "test.db"
        migrate(path)
        self.db = connect(path)
        self.user = authenticate(self.db,"customer@example.com","demo123")
        self.product = catalog(self.db)[0]
    def tearDown(self):
        self.db.close()
        self.temp.cleanup()
    def test_auth(self):
        self.assertEqual(self.user["role"],"customer")
        self.assertIsNone(authenticate(self.db,"customer@example.com","wrong"))
    def test_stock_validation(self):
        with self.assertRaises(ValueError):
            add_to_cart(self.db,self.user["id"],self.product["id"],self.product["stock"]+1)
    def test_catalog_sort(self):
        prices = [p["price"] for p in catalog(self.db,sort="cheap")]
        self.assertEqual(prices,sorted(prices))
    def test_checkout(self):
        uid,pid = self.user["id"],self.product["id"]
        add_to_cart(self.db,uid,pid,1)
        self.db.commit()
        with self.db:
            order_id = checkout(self.db,uid)
        self.assertIsNotNone(self.db.execute("SELECT id FROM orders WHERE id=?",(order_id,)).fetchone())
        self.assertEqual(self.db.execute("SELECT stock FROM products WHERE id=?",(pid,)).fetchone()[0],self.product["stock"]-1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM cart_items WHERE user_id=?",(uid,)).fetchone()[0],0)
if __name__ == "__main__":
    unittest.main()
