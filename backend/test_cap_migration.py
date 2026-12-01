import json
import tempfile
import unittest
from backend.server import Catalogue
from backend.cap_migration import restore_cap

class CapMigrationTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.catalogue=Catalogue(self.temp.name,"test-cap-password")
    def tearDown(self):
        self.temp.cleanup()
    def legacy(self,stock=0):
        with self.catalogue.connect() as db:
            product=json.loads(db.execute("SELECT data FROM products WHERE id='sample-3-0'").fetchone()[0])
            product["images"]=product["images"][:1];product["variants"]=[];product["stock"]=stock
            product["description"]="Existing edited description"
            db.execute("UPDATE products SET data=? WHERE id=?",(json.dumps(product),product["id"]))
    def test_restore_existing_cap_and_preserve_future_edits(self):
        self.legacy()
        with self.catalogue.connect() as db:
            self.assertTrue(restore_cap(db))
            cap=json.loads(db.execute("SELECT data FROM products WHERE id='sample-3-0'").fetchone()[0])
            self.assertEqual(len(cap["images"]),12)
            self.assertEqual([v["colour"] for v in cap["variants"]],["White","Black","Pink","Red","Baby Blue","Black with Red YHWH"])
            self.assertEqual(cap["description"],"Existing edited description")
            self.assertTrue(all(v["image"] in cap["images"] for v in cap["variants"]))
            self.assertEqual(sum(v["stock"] for v in cap["variants"]),0)
            cap["images"]=[];cap["variants"]=[]
            db.execute("UPDATE products SET data=? WHERE id=?",(json.dumps(cap),cap["id"]))
            self.assertFalse(restore_cap(db))
    def test_does_not_discard_unallocated_stock(self):
        self.legacy(5)
        with self.catalogue.connect() as db:
            with self.assertRaises(ValueError):
                restore_cap(db)
            cap=json.loads(db.execute("SELECT data FROM products WHERE id='sample-3-0'").fetchone()[0])
            self.assertEqual(cap["stock"],5)
            self.assertEqual(cap["variants"],[])
