"""KKM custom catalogue prototype. No payment or customer data."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit, parse_qs
if __package__:
    from . import inventory, accounts
else:
    import inventory, accounts

ROOT = Path(__file__).resolve().parent.parent
CATEGORIES = ["New Releases", "Limited Editions", "Sale", "Apparel", "Headwear", "Books", "Accessories", "Music + Audiobooks", "Bundles"]
MAX_BODY = 8 * 1024 * 1024

DEFAULT_TAXONOMY = {
    "Apparel": ["Hoody", "Tee"],
    "Headwear": ["Cap", "Beanie"],
    "Book": ["Book", "Devotional", "Journal", "Study guide", "Digital download"],
    "Accessory": ["Sticker pack", "Keychain", "Magnet", "Phone grip", "Coaster", "Tumbler", "Tapestry", "Patch", "Wristband"],
    "Music": ["Digital download"],
}

def legacy_classification(product):
    name = product.get("name", "").lower()
    category = product.get("category", "")
    old_format = product.get("format", "")
    if old_format in ["Audiobook", "Music download"] or category == "Music + Audiobooks":
        return "Music", "Digital download"
    if category == "Apparel":
        return "Apparel", "Hoody" if "hood" in name else "Tee"
    if category == "Headwear":
        return "Headwear", "Beanie" if "beanie" in name else "Cap"
    if category in ["Books", "Books + Journals", "Books + Study Guides", "Journals"] or old_format in ["Book", "Journal", "PDF"]:
        subtype = "Digital download" if old_format == "PDF" else "Journal" if "journal" in name else "Study guide" if "study guide" in name else "Devotional" if "devotional" in name else "Book"
        return "Book", subtype
    for subtype in DEFAULT_TAXONOMY["Accessory"]:
        if subtype.lower() in name:
            return "Accessory", subtype
    return "", ""  # Do not invent a classification for unmatched legacy items.


class Invalid(ValueError):
    pass

def text(value, limit=500):
    if not isinstance(value, str) or len(value) > limit:
        raise Invalid("Invalid text field.")
    return value.strip()

def image_url(value):
    value = text(value, 2048)
    if not value:
        return ""
    if re.fullmatch(r"/uploads/[a-f0-9]{32}\.(png|jpg|webp)", value):
        return value
    u = urlsplit(value)
    if u.scheme == "https" and u.netloc and not u.username and not u.password:
        return value
    raise Invalid("Use an uploaded image or an HTTPS image URL.")

def validate(data, product_id, taxonomy):
    if not isinstance(data, dict):
        raise Invalid("Product must be an object.")
    name = text(data.get("name", ""), 200)
    if not name:
        raise Invalid("Product name is required.")
    categories = data.get("categories", [])
    if not isinstance(categories, list) or not categories or any(x not in CATEGORIES for x in categories):
        raise Invalid("Choose at least one category.")
    price = data.get("price")
    if isinstance(price, bool) or not isinstance(price, (int, float)) or not 0 <= price <= 100000 or round(price, 2) != price:
        raise Invalid("Enter a valid price with at most two decimal places.")
    stock = data.get("stock", 0)
    if type(stock) is not int or not 0 <= stock <= 1000000:
        raise Invalid("Stock must be a whole number.")
    status = data.get("status", "draft")
    if status not in ["draft", "published"]:
        raise Invalid("Invalid publication status.")
    images = data.get("images", [])
    variants = data.get("variants", [])
    if not isinstance(images, list) or len(images) > 12:
        raise Invalid("Use at most 12 images.")
    if not isinstance(variants, list) or len(variants) > 100:
        raise Invalid("Use at most 100 variants.")
    clean_variants = []
    for variant in variants:
        if not isinstance(variant, dict):
            raise Invalid("Invalid variant.")
        count = variant.get("stock", 0)
        if type(count) is not int or not 0 <= count <= 1000000:
            raise Invalid("Variant stock must be a whole number.")
        clean_variants.append({"colour": text(variant.get("colour", ""), 80), "size": text(variant.get("size", ""), 40), "stock": count, "image": image_url(variant.get("image", ""))})
    images = [image_url(x) for x in images if x]
    fmt = text(data.get("format", ""), 80)
    subcategory = text(data.get("subcategory", ""), 80)
    if fmt not in taxonomy:
        raise Invalid("Choose a format.")
    if subcategory not in taxonomy[fmt]:
        raise Invalid("Choose a subcategory for the selected format.")
    sizes = data.get("size", [])
    colours = data.get("colour", [])
    if not isinstance(sizes, list) or not isinstance(colours, list) or len(sizes) > 100 or len(colours) > 100:
        raise Invalid("Invalid product options.")
    return {"id": product_id, "name": name, "description": text(data.get("description", ""), 10000),
            "categories": list(dict.fromkeys(categories)), "category": categories[0],
            "price": price, "stock": stock, "status": status, "images": images,
            "image": images[0] if images else "", "variants": clean_variants,
            "size": list(dict.fromkeys([v["size"] for v in clean_variants if v["size"]] or [text(x, 40) for x in sizes])),
            "colour": list(dict.fromkeys([v["colour"] for v in clean_variants if v["colour"]] or [text(x, 80) for x in colours])),
            "collection": text(data.get("collection", ""), 100), "format": fmt, "subcategory": subcategory,
            "availability": "Preview", "updated": int(time.time())}

class Catalogue:
    def __init__(self, directory, password):
        if len(password) < 12:
            raise ValueError("Choose an admin password of at least 12 characters.")
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.uploads = self.directory / "uploads"
        self.uploads.mkdir(exist_ok=True)
        self.db = self.directory / "catalogue.sqlite3"
        self.salt = secrets.token_bytes(16)
        self.password_hash = hashlib.scrypt(password.encode(), salt=self.salt, n=16384, r=8, p=1)
        self.sessions = {}
        self.attempts = {}
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS products (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT)")
            inventory.init(db)
            accounts.init(db)
            if not db.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
                for product in json.loads((ROOT / "backend/seed.json").read_text()):
                    db.execute("INSERT INTO products VALUES (?, ?)", (product["id"], json.dumps(product)))
                db.execute("INSERT INTO metadata VALUES ('seeded','1')")

            if not db.execute("SELECT 1 FROM metadata WHERE key='taxonomy'").fetchone():
                db.execute("INSERT INTO metadata VALUES ('taxonomy',?)", (json.dumps(DEFAULT_TAXONOMY),))
            for product_id, raw in db.execute("SELECT id,data FROM products").fetchall():
                product = json.loads(raw)
                if "subcategory" not in product:
                    product["format"], product["subcategory"] = legacy_classification(product)
                    db.execute("UPDATE products SET data=? WHERE id=?", (json.dumps(product), product_id))


    def connect(self):
        return sqlite3.connect(self.db)

    def products(self, admin=False):
        with self.connect() as db:
            products = [json.loads(row[0]) for row in db.execute("SELECT data FROM products ORDER BY rowid")]
        return products if admin else [p for p in products if p["status"] == "published"]


    def taxonomy(self):
        with self.connect() as db:
            return json.loads(db.execute("SELECT value FROM metadata WHERE key='taxonomy'").fetchone()[0])

    def change_taxonomy(self, data):
        if not isinstance(data, dict):
            raise Invalid("Invalid category change.")
        action = data.get("action")
        kind = data.get("kind")
        name = text(data.get("name", ""), 80)
        parent = text(data.get("parent", ""), 80)
        if action not in ["add", "remove"] or kind not in ["format", "subcategory"] or not name:
            raise Invalid("Enter a category or subcategory name.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            taxonomy = json.loads(db.execute("SELECT value FROM metadata WHERE key='taxonomy'").fetchone()[0])
            products = [json.loads(row[0]) for row in db.execute("SELECT data FROM products")]
            if kind == "format":
                if action == "add":
                    if len(taxonomy) >= 50 or any(x.casefold() == name.casefold() for x in taxonomy):
                        raise Invalid("That category already exists, or the category limit has been reached.")
                    taxonomy[name] = []
                else:
                    if name not in taxonomy:
                        raise Invalid("Category not found.")
                    if any(p.get("format") == name for p in products):
                        raise Invalid("Move products to another format before removing this category.")
                    del taxonomy[name]
            else:
                if parent not in taxonomy:
                    raise Invalid("Choose a category first.")
                if action == "add":
                    if len(taxonomy[parent]) >= 100 or any(x.casefold() == name.casefold() for x in taxonomy[parent]):
                        raise Invalid("That subcategory already exists, or the subcategory limit has been reached.")
                    taxonomy[parent].append(name)
                else:
                    if name not in taxonomy[parent]:
                        raise Invalid("Subcategory not found.")
                    if any(p.get("format") == parent and p.get("subcategory") == name for p in products):
                        raise Invalid("Move products to another subcategory before removing this one.")
                    taxonomy[parent].remove(name)
            db.execute("UPDATE metadata SET value=? WHERE key='taxonomy'", (json.dumps(taxonomy),))
        return taxonomy


def handler_for(catalogue):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass  # Never put request bodies, passwords or cookies into logs.

        def reply(self, status, data=None, headers=None, raw=None, mime="application/json"):
            if status in [200,201] and self.command in ["POST","PUT"] and self.path.startswith("/api/admin/") and self.path not in ["/api/admin/login","/api/admin/logout"]:
                session=self.session()
                if session:
                    with catalogue.connect() as db:
                        db.execute("INSERT INTO staff_audit(created,user_id,action) VALUES (?,?,?)",(int(time.time()),session[1].get("user_id") or "bootstrap",self.command+" "+urlsplit(self.path).path))
            body = raw if raw is not None else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def body(self):
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise Invalid("Request is empty or too large.")
            if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
                raise Invalid("Expected JSON.")
            return json.loads(self.rfile.read(length))

        def session(self):
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", ""))
                token = cookie["kkm_admin"].value
            except (KeyError, Exception):
                return None
            session = catalogue.sessions.get(token)
            if session and session.get("user_id"):
                with catalogue.connect() as db: user=accounts.actor(db,session["user_id"])
                if not user or not user[4] or user[7]!=session.get("version"): session=None
            if not session or session["expires"] < time.time():
                catalogue.sessions.pop(token, None)
                return None
            return token, session

        def authorised(self, write=False):
            session = self.session()
            if not session:
                self.reply(401, {"error": "Sign in to manage products."})
                return False
            if write and not hmac.compare_digest(self.headers.get("X-CSRF-Token", ""), session[1]["csrf"]):
                self.reply(403, {"error": "Session check failed. Sign in again."})
                return False
            if write and session[1].get("role")=="viewer" and urlsplit(self.path).path!="/api/admin/logout":
                self.reply(403, {"error":"Your account has read-only access."})
                return False
            return True

        def administrator(self):
            session=self.session()
            if not session or session[1].get("role","administrator")!="administrator":
                self.reply(403, {"error":"Administrator access is required."})
                return False
            return True

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/api/admin/users":
                if not self.authorised() or not self.administrator(): return
                return self.reply(200, accounts.listing(catalogue))
            if path in ["/api/admin/inventory", "/api/admin/orders", "/api/admin/reports", "/api/admin/reports.csv"]:
                if not self.authorised():
                    return
                query = parse_qs(urlsplit(self.path).query)
                try:
                    with catalogue.connect() as db:
                        db.execute("BEGIN IMMEDIATE")
                        if path.endswith("/inventory"):
                            result = {"inventory": inventory.listing(db)}
                        elif path.endswith("/orders"):
                            result = {"orders": inventory.order_list(db)}
                        else:
                            result = inventory.report(db, query.get("from", [""])[0], query.get("to", [""])[0])
                    if path.endswith(".csv"):
                        return self.reply(200, raw=inventory.csv_report(result), mime="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="kkm-test-report.csv"'})
                    return self.reply(200, result)
                except inventory.InventoryError as error:
                    return self.reply(400, {"error": str(error)})
            if path == "/api/taxonomy":
                return self.reply(200, {"taxonomy": catalogue.taxonomy()})
            if path == "/api/products":
                with catalogue.connect() as db:
                    db.execute("BEGIN IMMEDIATE")
                    stock={(row["product_id"],row["sku"]):row["available"] for row in inventory.listing(db)}
                    public=[product for product in inventory.products(db).values() if product.get("status")=="published"]
                    for product in public:
                        for key,option in inventory.slots(product):
                            option["available"]=stock.get((product["id"],key),0)
                return self.reply(200, {"products": public})
            if path == "/api/admin/session":
                if not self.authorised():
                    return
                return self.reply(200, {"csrf": self.session()[1]["csrf"], "categories": CATEGORIES, "taxonomy": catalogue.taxonomy(), "role":self.session()[1].get("role","administrator")})
            if path == "/api/admin/products":
                if not self.authorised():
                    return
                return self.reply(200, {"products": catalogue.products(True)})
            if path.startswith("/api/"):
                return self.reply(404, {"error": "Not found."})
            if path.startswith("/uploads/"):
                if not re.fullmatch(r"/uploads/[a-f0-9]{32}\.(png|jpg|webp)", path):
                    return self.reply(404, {"error": "Not found."})
                file = catalogue.uploads / path.rsplit("/", 1)[1]
            else:
                decoded = unquote(path)
                if decoded in ["/", "/admin"]:
                    decoded = "/index.html" if decoded == "/" else "/admin.html"
                relative = Path(decoded.lstrip("/"))
                if any(part.startswith(".") for part in relative.parts) or relative.parts[:1] == ("backend",):
                    return self.reply(404, {"error": "Not found."})
                file = (ROOT / relative).resolve()
                if not file.is_relative_to(ROOT):
                    return self.reply(404, {"error": "Not found."})
            types = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".ttf": "font/ttf", ".woff2": "font/woff2"}
            if file.suffix.lower() not in types or not file.is_file():
                return self.reply(404, {"error": "Not found."})
            return self.reply(200, raw=file.read_bytes(), mime=types[file.suffix.lower()])

        def do_POST(self):
            self.mutate()

        def do_PUT(self):
            self.mutate()

        def mutate(self):
            path = urlsplit(self.path).path
            try:
                if path in ["/api/account/accept","/api/account/forgot"] and self.command=="POST":
                    ip="account:"+self.client_address[0]
                    recent=[t for t in catalogue.attempts.get(ip,[]) if t>time.time()-300]
                    catalogue.attempts[ip]=recent
                    if len(recent)>=10: return self.reply(429,{"error":"Too many attempts. Wait five minutes."})
                    recent.append(time.time())
                    if path.endswith("/accept"):
                        accounts.accept(catalogue,self.body())
                        return self.reply(200,{"ok":True})
                    accounts.forgot(catalogue,self.body())
                    return self.reply(200,{"message":"If an active account exists, a reset link has been added to the administrator test outbox. Ask your administrator for it."})
                if path == "/api/test-checkout" and self.command == "POST":
                    # JSON plus a custom header prevents cross-site form submissions.
                    origin=self.headers.get("Origin")
                    if self.headers.get("X-KKM-Test-Checkout")!="1" or (origin and urlsplit(origin).netloc!=self.headers.get("Host")):
                        return self.reply(403, {"error":"Open checkout from the development shop."})
                    return self.reply(200, inventory.checkout(catalogue,self.body()))
                if path == "/api/admin/login" and self.command == "POST":
                    data = self.body()
                    if not isinstance(data, dict):
                        raise Invalid("Invalid login.")
                    ip = self.client_address[0]
                    recent = [t for t in catalogue.attempts.get(ip, []) if t > time.time() - 300]
                    catalogue.attempts[ip] = recent
                    if len(recent) >= 10:
                        return self.reply(429, {"error": "Too many attempts. Wait five minutes."})
                    candidate = text(data.get("password", ""), 1024)
                    user=None
                    if data.get("email"):
                        try: user=accounts.authenticate(catalogue,data["email"],candidate)
                        except accounts.AccountError: pass
                        valid=user is not None
                    else:
                        with catalogue.connect() as db: allowed=accounts.bootstrap(db)
                        attempt_hash = hashlib.scrypt(candidate.encode(), salt=catalogue.salt, n=16384, r=8, p=1)
                        valid=allowed and hmac.compare_digest(attempt_hash,catalogue.password_hash)
                    if not valid:
                        recent.append(time.time())
                        return self.reply(401, {"error":"Email or password is incorrect. For the initial owner login, leave email blank."})
                    token = secrets.token_urlsafe(32)
                    csrf = secrets.token_urlsafe(32)
                    catalogue.sessions = {k:v for k,v in catalogue.sessions.items() if v["expires"] > time.time()}
                    catalogue.sessions[token] = {"csrf": csrf, "expires": time.time() + 8 * 3600, "role":user[3] if user else "administrator","user_id":user[0] if user else None,"version":user[7] if user else 0}
                    secure = "; Secure" if os.environ.get("KKM_SECURE_COOKIE") == "1" else ""
                    return self.reply(200, {"csrf": csrf, "categories": CATEGORIES, "taxonomy": catalogue.taxonomy(), "role":user[3] if user else "administrator"}, {"Set-Cookie": f"kkm_admin={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800{secure}"})
                if not self.authorised(True):
                    return
                if path == "/api/admin/users" and self.command=="POST":
                    if not self.administrator(): return
                    accounts.manage(catalogue,self.body(),self.session()[1].get("user_id") or "bootstrap")
                    return self.reply(200,accounts.listing(catalogue))
                if path in ["/api/admin/test-orders", "/api/admin/order-status", "/api/admin/returns", "/api/admin/stock-count"] and self.command == "POST":
                    actions = {"/api/admin/test-orders":"orders", "/api/admin/order-status":"status", "/api/admin/returns":"returns", "/api/admin/stock-count":"adjust"}
                    reference = inventory.mutate(catalogue, actions[path], self.body())
                    return self.reply(200, {"reference": reference, "test_only": True})
                if path == "/api/admin/taxonomy" and self.command == "POST":
                    return self.reply(200, {"taxonomy": catalogue.change_taxonomy(self.body())})
                if path == "/api/admin/logout" and self.command == "POST":
                    catalogue.sessions.pop(self.session()[0], None)
                    return self.reply(200, {"ok": True}, {"Set-Cookie": "kkm_admin=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
                if path == "/api/admin/images" and self.command == "POST":
                    data = self.body()
                    if not isinstance(data, dict):
                        raise Invalid("Invalid upload.")
                    try:
                        raw = base64.b64decode(data.get("data", ""), validate=True)
                    except (ValueError, TypeError):
                        raise Invalid("Invalid image data.")
                    if not 0 < len(raw) <= 5 * 1024 * 1024:
                        raise Invalid("Images must be under 5 MB.")
                    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
                        ext = "png"
                    elif raw.startswith(b"\xff\xd8\xff"):
                        ext = "jpg"
                    elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
                        ext = "webp"
                    else:
                        raise Invalid("Use a PNG, JPEG or WebP image.")
                    filename = secrets.token_hex(16) + "." + ext
                    (catalogue.uploads / filename).write_bytes(raw)
                    return self.reply(201, {"url": "/uploads/" + filename})
                if path == "/api/admin/products" and self.command == "POST":
                    product_id = secrets.token_hex(12)
                    product = validate(self.body(), product_id, catalogue.taxonomy())
                    with catalogue.connect() as db:
                        inventory.stock_edit(db, {"id":product_id,"stock":0}, product)
                        db.execute("INSERT INTO products VALUES (?,?)", (product_id, json.dumps(product)))
                    return self.reply(201, {"product": product})
                match = re.fullmatch(r"/api/admin/products/([a-zA-Z0-9_-]+)", path)
                if match and self.command == "PUT":
                    product_id = match[1]
                    changes = self.body()
                    product = validate(changes, product_id, catalogue.taxonomy())
                    with catalogue.connect() as db:
                        db.execute("BEGIN IMMEDIATE")
                        old = db.execute("SELECT data FROM products WHERE id=?", (product_id,)).fetchone()
                        if not old:
                            return self.reply(404, {"error": "Product not found."})
                        previous = json.loads(old[0])
                        if changes.get("revision", 0) != previous.get("revision", 0):
                            raise Invalid("This product changed since it was opened. Reopen it before saving.")
                        inventory.stock_edit(db, previous, product)
                        # Retain the approved existing cap demo link, never accept arbitrary URLs.
                        if previous.get("url") == "yhwh-cap.html":
                            product["url"] = "yhwh-cap.html"
                        db.execute("UPDATE products SET data=? WHERE id=?", (json.dumps(product), product_id))
                    return self.reply(200, {"product": product})
                return self.reply(404, {"error": "Not found."})
            except (Invalid, inventory.InventoryError, accounts.AccountError) as error:
                return self.reply(400, {"error": str(error)})
            except (ValueError, TypeError, OverflowError):
                return self.reply(400, {"error": "Invalid request. Check the product fields and image format."})

    return Handler

def make_server(directory, password, host="127.0.0.1", port=8000):
    return ThreadingHTTPServer((host, port), handler_for(Catalogue(directory, password)))

if __name__ == "__main__":
    import getpass
    password = os.environ.get("KKM_ADMIN_PASSWORD") or getpass.getpass("Choose a prototype admin password (12+ characters): ")
    server = make_server(os.environ.get("KKM_DATA_DIR", str(ROOT / "backend/var")), password,
                         os.environ.get("KKM_HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000")))
    print("KKM prototype ready at http://127.0.0.1:" + str(server.server_port) + "/admin")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
