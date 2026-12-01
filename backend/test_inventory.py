import concurrent.futures
import json
import unittest
from backend import test_server

class InventoryTest(unittest.TestCase):
    tearDown = test_server.BackendTest.tearDown
    request = test_server.BackendTest.request
    login = test_server.BackendTest.login
    product = test_server.BackendTest.product

    def setUp(self):
        test_server.BackendTest.setUp(self)
        self.login()
        status,result,_=self.request("POST","/api/admin/products",self.product(name="Stock test cap",status="published",stock=10,variants=[{"colour":"Red","size":"One size","stock":10,"image":""}]))
        self.assertEqual(status,201)
        self.product_id=result["product"]["id"]
        self.key=json.dumps(["Red","One size"],separators=(",",":"))

    def reserve(self,quantity):
        return self.request("POST","/api/admin/test-orders",{"lines":[{"product_id":self.product_id,"sku":self.key,"quantity":quantity}]})

    def stock(self):
        return next(row for row in self.request("GET","/api/admin/inventory")[1]["inventory"] if row["product_id"]==self.product_id)

    def test_reservation_payment_and_duplicate_notification(self):
        status,data,_=self.reserve(3);self.assertEqual(status,200)
        order_id=data["reference"]
        self.assertEqual((self.stock()["stock"],self.stock()["reserved"],self.stock()["available"]),(10,3,7))
        self.assertEqual(self.reserve(8)[0],400)
        payment={"order_id":order_id,"status":"paid"}
        self.assertEqual(self.request("POST","/api/admin/order-status",payment)[0],200)
        self.assertEqual(self.request("POST","/api/admin/order-status",payment)[0],200)
        self.assertEqual((self.stock()["stock"],self.stock()["reserved"]),(7,0))
        report=self.request("GET","/api/admin/reports")[1]
        self.assertEqual((report["paid_orders"],report["gross_cents"],report["units_sold"]),(1,7650,3))
        self.assertEqual(self.request("POST","/api/admin/order-status",{"order_id":order_id,"status":"cancelled"})[0],400)

    def test_failed_cancelled_and_expired_release_stock(self):
        for state in ["failed","cancelled"]:
            reference=self.reserve(4)[1]["reference"]
            self.assertEqual(self.request("POST","/api/admin/order-status",{"order_id":reference,"status":state})[0],200)
            self.assertEqual(self.stock()["available"],10)
        reference=self.reserve(4)[1]["reference"]
        # Test-only clock fixture through the DB, not a production expiration control.
        import sqlite3
        with sqlite3.connect(self.temp.name+"/catalogue.sqlite3") as db:
            db.execute("UPDATE test_orders SET expires=0 WHERE id=?",(reference,))
        self.assertEqual(self.stock()["available"],10)
        self.assertEqual(self.request("POST","/api/admin/order-status",{"order_id":reference,"status":"paid"})[0],400)

    def test_returns_counts_and_csv(self):
        reference=self.reserve(4)[1]["reference"]
        self.request("POST","/api/admin/order-status",{"order_id":reference,"status":"paid"})
        body={"order_id":reference,"line":0,"quantity":2,"restock":True,"request_id":"unique-return-1"}
        self.assertEqual(self.request("POST","/api/admin/returns",body)[0],200)
        self.assertEqual(self.request("POST","/api/admin/returns",body)[0],200)
        self.assertEqual(self.stock()["stock"],8)
        self.assertEqual(self.request("POST","/api/admin/returns",{**body,"request_id":"other-return","quantity":3})[0],400)
        report=self.request("GET","/api/admin/reports")[1]
        self.assertEqual((report["gross_cents"],report["refund_cents"],report["net_cents"]),(10200,5100,5100))
        self.assertEqual(report["best_sellers"][0]["units"],2)
        self.assertEqual(self.request("POST","/api/admin/stock-count",{"product_id":self.product_id,"sku":self.key,"count":5,"reason":"physical stocktake"})[0],200)
        self.assertEqual(self.stock()["stock"],5)
        csv=self.request("GET","/api/admin/reports.csv")[1].decode("utf-8-sig")
        self.assertIn("Stock test cap",csv);self.assertIn("Stock count: physical stocktake",csv)
        self.assertEqual(self.request("GET","/api/admin/reports?from=invalid")[0],400)
        self.assertEqual(self.request("GET","/api/admin/reports?from=2026-12-02&to=2026-12-01")[0],400)

    def test_concurrent_reservations_and_product_editor_protection(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(self.reserve,[6,6]))
        self.assertEqual(sorted(result[0] for result in results),[200,400])
        self.assertEqual(self.stock()["available"],4)
        updated=self.product(name="Stock test cap",status="published",variants=[{"colour":"Red","size":"One size","stock":5,"image":""}])
        self.assertEqual(self.request("PUT","/api/admin/products/"+self.product_id,updated)[0],400)
        self.assertEqual(self.request("POST","/api/admin/stock-count",{"product_id":self.product_id,"sku":self.key,"count":5,"reason":"count"})[0],400)
        self.assertEqual(self.request("GET","/api/admin/reports",authorised=False)[0],401)

    def test_stale_editor_cannot_overwrite_sale_stock(self):
        original=self.request("GET","/api/admin/products")[1]["products"]
        original=next(p for p in original if p["id"]==self.product_id)
        reference=self.reserve(2)[1]["reference"]
        self.assertEqual(self.request("POST","/api/admin/order-status",{"order_id":reference,"status":"paid"})[0],200)
        self.assertEqual(self.request("PUT","/api/admin/products/"+self.product_id,original)[0],400)
        self.assertEqual(self.stock()["stock"],8)
