import concurrent.futures
import http.client
import json
import unittest
from backend.test_inventory import InventoryTest

class CheckoutTest(InventoryTest):
    def checkout(self,body,header=True):
        connection=http.client.HTTPConnection("127.0.0.1",self.server.server_port)
        headers={"Content-Type":"application/json"}
        if header: headers["X-KKM-Test-Checkout"]="1"
        connection.request("POST","/api/test-checkout",json.dumps(body),headers)
        response=connection.getresponse()
        result=response.status,json.loads(response.read())
        connection.close()
        return result

    def body(self,reference="checkout-test-0001",quantity=2):
        return {"request_id":reference,"total_cents":5100,"lines":[{"product_id":self.product_id,"sku":self.key,"quantity":quantity}]}

    def test_storefront_review_complete_retry_and_report(self):
        data=self.body()
        status,quote=self.checkout({"lines":data["lines"],"review":True})
        self.assertEqual((status,quote["total_cents"]),(200,5100))
        self.assertEqual(self.stock()["available"],10)
        status,receipt=self.checkout(data)
        self.assertEqual(status,200)
        self.assertEqual(self.checkout(data),(200,receipt))
        self.assertEqual(self.checkout({**data,"review":True}),(200,receipt))
        self.assertEqual(self.stock()["stock"],8)
        report=self.request("GET","/api/admin/reports")[1]
        self.assertEqual((report["paid_orders"],report["gross_cents"]),(1,5100))
        orders=self.request("GET","/api/admin/orders")[1]["orders"]
        self.assertEqual(orders[0]["id"],receipt["reference"])
        self.assertEqual(orders[0]["status"],"paid")

    def test_reject_stale_price_soldout_invalid_and_personal_data(self):
        data=self.body()
        for bad in [{**data,"total_cents":1},{**data,"email":"person@example.com"},{**data,"lines":[None]},{**data,"lines":data["lines"]*2}]:
            self.assertEqual(self.checkout(bad)[0],400)
        self.assertEqual(self.checkout(data,False)[0],403)
        self.assertEqual(self.checkout(self.body(quantity=11))[0],400)
        self.assertEqual(self.stock()["stock"],10)
        self.assertEqual(self.request("GET","/api/admin/orders")[1]["orders"],[])

    def test_concurrent_duplicate_and_oversell(self):
        data=self.body()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(lambda _:self.checkout(data),range(2)))
        self.assertEqual(result[0],result[1])
        self.assertEqual(self.stock()["stock"],8)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            result=list(pool.map(lambda key:self.checkout({**self.body(key,quantity=6),"total_cents":15300}),["concurrent-test-001","concurrent-test-002"]))
        self.assertEqual(sorted(status for status,_ in result),[200,400])
        self.assertEqual(self.stock()["stock"],2)

if __name__=="__main__":unittest.main()
