import base64
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from backend.server import make_server

class BackendTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.password = "test-only-password-123"
        self.server = make_server(self.temp.name, self.password, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = ""
        self.csrf = ""

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, method, path, body=None, authorised=True):
        if method == "PUT" and path.startswith("/api/admin/products/") and isinstance(body, dict) and "revision" not in body:
            current = self.request("GET", "/api/admin/products")[1].get("products", [])
            match = next((product for product in current if product["id"] == path.rsplit("/", 1)[1]), {})
            body = {**body, "revision": match.get("revision", 0)}
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        headers = {"Content-Type": "application/json"}
        if authorised:
            headers.update({"Cookie": self.cookie, "X-CSRF-Token": self.csrf})
        connection.request(method, path, None if body is None else json.dumps(body), headers)
        response = connection.getresponse()
        content = response.read()
        result = (response.status, json.loads(content) if "application/json" in response.getheader("Content-Type", "") else content, response.getheaders())
        connection.close()
        return result

    def login(self):
        status, data, headers = self.request("POST", "/api/admin/login", {"password": self.password})
        self.assertEqual(status, 200)
        self.csrf = data["csrf"]
        self.cookie = next(v for k,v in headers if k.lower() == "set-cookie").split(";")[0]
        self.assertIn("HttpOnly", str(headers))
        self.assertIn("SameSite=Strict", str(headers))

    def product(self, **overrides):
        return {"name": "Test cap", "description": "Mock content", "price": 25.50,
                "stock": 4, "status": "draft", "format": "Headwear", "subcategory": "Cap", "categories": ["Headwear", "Limited Editions"],
                "images": [], "variants": [{"colour":"Red","size":"One size","stock":4,"image":""}], **overrides}

    def test_auth_and_private_files(self):
        self.assertEqual(self.request("POST", "/api/admin/products", self.product())[0], 401)
        self.assertEqual(self.request("GET", "/api/admin/products")[0], 401)
        for path in ["/backend/server.py", "/backend/var/catalogue.sqlite3", "/.git/config", "/%2e%2e/backend/server.py"]:
            self.assertEqual(self.request("GET", path)[0], 404)
        self.login()
        old = self.csrf
        self.csrf = "wrong"
        self.assertEqual(self.request("POST", "/api/admin/products", self.product())[0], 403)
        self.csrf = old
        self.assertEqual(self.request("POST", "/api/admin/logout", {})[0], 200)
        self.assertEqual(self.request("GET", "/api/admin/products")[0], 401)

    def test_draft_publish_update_and_persistence(self):
        self.login()
        status, data, _ = self.request("POST", "/api/admin/products", self.product())
        self.assertEqual(status, 201)
        product_id = data["product"]["id"]
        self.assertFalse(any(x["id"] == product_id for x in self.request("GET","/api/products")[1]["products"]))
        published = self.product(status="published")
        self.assertEqual(self.request("PUT", "/api/admin/products/"+product_id, published)[0], 200)
        public = self.request("GET", "/api/products")[1]["products"]
        item = next(p for p in public if p["id"] == product_id)
        self.assertEqual(item["colour"], ["Red"])
        self.assertEqual(item["price"], 25.50)
        self.server.shutdown(); self.server.server_close(); self.thread.join()
        self.server = make_server(self.temp.name, self.password, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.assertTrue(any(x["id"] == product_id for x in self.request("GET","/api/products")[1]["products"]))
        self.assertEqual(self.request("GET", "/api/admin/products")[0], 401)
        self.login()
        self.assertEqual(self.request("PUT", "/api/admin/products/"+product_id, self.product(status="draft"))[0],200)
        self.assertFalse(any(x["id"] == product_id for x in self.request("GET","/api/products")[1]["products"]))

    def test_upload_and_validation(self):
        self.login()
        png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j6hcAAAAASUVORK5CYII=")
        status, image, _ = self.request("POST","/api/admin/images",{"data":base64.b64encode(png).decode()})
        self.assertEqual(status,201)
        self.assertEqual(self.request("GET",image["url"])[1],png)
        status, product, _ = self.request("POST","/api/admin/products",self.product(images=[image["url"]]))
        self.assertEqual(status,201)
        self.assertEqual(product["product"]["image"],image["url"])
        for bad in [self.product(price=-1),self.product(stock=1.5),self.product(categories=["unknown"]),self.product(images=["javascript:alert(1)"]),self.product(variants=[{"stock":-1}])]:
            self.assertEqual(self.request("POST","/api/admin/products",bad)[0],400)
        self.assertEqual(self.request("POST","/api/admin/images",{"data":base64.b64encode(b"<svg></svg>").decode()})[0],400)


    def test_taxonomy_management_and_persistence(self):
        expected = {
            "Apparel": ["Hoody", "Tee"],
            "Headwear": ["Cap", "Beanie"],
            "Book": ["Book", "Devotional", "Journal", "Study guide", "Digital download"],
            "Accessory": ["Sticker pack", "Keychain", "Magnet", "Phone grip", "Coaster", "Tumbler", "Tapestry", "Patch", "Wristband"],
            "Music": ["Digital download"],
        }
        self.assertEqual(self.request("GET", "/api/taxonomy")[1]["taxonomy"], expected)
        body = {"action":"add","kind":"format","name":"Test type"}
        self.assertEqual(self.request("POST","/api/admin/taxonomy",body)[0],401)
        self.login()
        self.assertEqual(self.request("POST","/api/admin/taxonomy",body)[0],200)
        self.assertEqual(self.request("POST","/api/admin/taxonomy",body)[0],400)
        sub = {"action":"add","kind":"subcategory","parent":"Test type","name":"Test subtype"}
        self.assertEqual(self.request("POST","/api/admin/taxonomy",sub)[0],200)
        status, saved, _ = self.request("POST","/api/admin/products",self.product(format="Test type",subcategory="Test subtype"))
        self.assertEqual(status,201)
        self.assertEqual(self.request("POST","/api/admin/taxonomy",{**body,"action":"remove"})[0],400)
        self.assertEqual(self.request("POST","/api/admin/taxonomy",{**sub,"action":"remove"})[0],400)
        self.assertEqual(self.request("POST","/api/admin/products",self.product(format="Headwear",subcategory="Tee"))[0],400)
        self.server.shutdown();self.server.server_close();self.thread.join()
        self.server=make_server(self.temp.name,self.password,port=0)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.login()
        self.assertEqual(self.request("GET","/api/taxonomy")[1]["taxonomy"]["Test type"],["Test subtype"])
        product_id=saved["product"]["id"]
        self.assertEqual(self.request("PUT","/api/admin/products/"+product_id,self.product())[0],200)
        self.assertEqual(self.request("POST","/api/admin/taxonomy",{**sub,"action":"remove"})[0],200)
        self.assertEqual(self.request("POST","/api/admin/taxonomy",{**body,"action":"remove"})[0],200)

    def test_login_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.request("POST","/api/admin/login",{"password":"incorrect"})[0],401)
        self.assertEqual(self.request("POST","/api/admin/login",{"password":self.password})[0],429)

if __name__ == "__main__":
    unittest.main()
