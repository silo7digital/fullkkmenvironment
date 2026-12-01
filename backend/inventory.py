"""Custom test order, stock ledger and reporting logic. No payment processing."""
import csv
import io
import json
import secrets
import time
from datetime import datetime, timezone

class InventoryError(ValueError):
    pass

def now():
    return int(time.time())

def integer(value, minimum=0, maximum=1000000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise InventoryError("Enter a valid whole-number quantity.")
    return value

def sku(variant):
    return json.dumps([variant.get("colour",""),variant.get("size","")],separators=(",",":"))

def slots(product):
    if product.get("variants"):
        return [(sku(v),v) for v in product["variants"]]
    return [("",product)]

def unit_price(product):
    return round(product["price"]*100)

def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS test_orders (id TEXT PRIMARY KEY, created INTEGER, status TEXT, expires INTEGER, data TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS stock_ledger (id INTEGER PRIMARY KEY, created INTEGER, product_id TEXT, sku TEXT, change INTEGER, reason TEXT, order_id TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS order_events (id INTEGER PRIMARY KEY, created INTEGER, order_id TEXT, kind TEXT, amount INTEGER, data TEXT)")

def checkout(catalogue, data):
    """Commit a simulated storefront sale once, using server prices and stock."""
    if not isinstance(data, dict) or set(data) - {"lines", "request_id", "total_cents", "review"}:
        raise InventoryError("Use test checkout without personal or payment details.")
    lines=data.get("lines")
    if not isinstance(lines,list) or not 1<=len(lines)<=50 or any(not isinstance(line,dict) for line in lines):
        raise InventoryError("Choose valid cart items.")
    canonical=json.dumps(lines,sort_keys=True,separators=(",",":"))
    with catalogue.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS storefront_checkouts (request_id TEXT PRIMARY KEY, cart TEXT NOT NULL, receipt TEXT NOT NULL)")
        reference=data.get("request_id")
        if data.get("review") is not True or reference is not None:
            if not isinstance(reference,str) or not 16<=len(reference)<=100:
                raise InventoryError("A checkout reference is required.")
            previous=db.execute("SELECT cart,receipt FROM storefront_checkouts WHERE request_id=?",(reference,)).fetchone()
            if previous:
                if previous[0]!=canonical:
                    raise InventoryError("This checkout reference belongs to a different cart.")
                return json.loads(previous[1])
        order_id=create_order(db,{"lines":lines})
        order=json.loads(db.execute("SELECT data FROM test_orders WHERE id=?",(order_id,)).fetchone()[0])
        receipt={"reference":order_id, "lines":order["lines"], "total_cents":order["total_cents"], "test_only":True}
        if data.get("review") is True:
            db.execute("DELETE FROM test_orders WHERE id=?",(order_id,))
            receipt.pop("reference")
            return receipt
        if type(data.get("total_cents")) is not int or data["total_cents"]!=order["total_cents"]:
            raise InventoryError("Prices changed. Review your checkout again.")
        change_status(db,{"order_id":order_id,"status":"paid"})
        db.execute("INSERT INTO storefront_checkouts VALUES (?,?,?)",(reference,canonical,json.dumps(receipt)))
        return receipt

def expire(db):
    db.execute("UPDATE test_orders SET status='expired' WHERE status='pending' AND expires<=?",(now(),))

def reserved(db,product_id,key):
    count=0
    for raw, in db.execute("SELECT data FROM test_orders WHERE status='pending'"):
        count+=sum(line["quantity"] for line in json.loads(raw)["lines"] if line["product_id"]==product_id and line["sku"]==key)
    return count

def products(db):
    return {row[0]:json.loads(row[1]) for row in db.execute("SELECT id,data FROM products")}

def save_product(db,product):
    product["revision"]=product.get("revision",0)+1
    if product.get("variants"):
        product["stock"]=sum(v["stock"] for v in product["variants"])
    db.execute("UPDATE products SET data=? WHERE id=?",(json.dumps(product),product["id"]))

def stock_edit(db,previous,updated):
    """Record product-editor changes and protect outstanding reservations."""
    expire(db)
    updated["revision"]=previous.get("revision",0)+1
    old=dict(slots(previous));new=dict(slots(updated))
    if len(new)!=len(slots(updated)):
        raise InventoryError("Each size and colour combination must be unique.")
    for key in old.keys() | new.keys():
        after=new.get(key,{}).get("stock",0)
        if after<reserved(db,previous["id"],key):
            raise InventoryError("This stock is reserved by a test order. Complete or cancel that order first.")
        change=after-old.get(key,{}).get("stock",0)
        if change:
            db.execute("INSERT INTO stock_ledger(created,product_id,sku,change,reason,order_id) VALUES (?,?,?,?,?,?)",(now(),previous["id"],key,change,"Product editor adjustment",""))
    if updated.get("variants"):
        updated["stock"]=sum(v["stock"] for v in updated["variants"])

def stock_change(db,product_id,key,change,reason,order_id=""):
    row=db.execute("SELECT data FROM products WHERE id=?",(product_id,)).fetchone()
    if not row:
        raise InventoryError("Product no longer exists.")
    product=json.loads(row[0]);options=dict(slots(product))
    if key not in options:
        raise InventoryError("Product variant no longer exists.")
    new=options[key].get("stock",0)+change
    if new<0:
        raise InventoryError("Insufficient stock.")
    options[key]["stock"]=new
    save_product(db,product)
    db.execute("INSERT INTO stock_ledger(created,product_id,sku,change,reason,order_id) VALUES (?,?,?,?,?,?)",(now(),product_id,key,change,reason,order_id))

def listing(db):
    expire(db)
    rows=[]
    for product in products(db).values():
        for key,variant in slots(product):
            held=reserved(db,product["id"],key);on_hand=variant.get("stock",0)
            rows.append({"product_id":product["id"],"sku":key,"name":product["name"],"variant":(" / ".join(x for x in [variant.get("colour"),variant.get("size")] if x) if key else "Standard"),
                         "stock":on_hand,"reserved":held,"available":on_hand-held,"low_stock":on_hand-held<=5,
                         "price":product["price"],"status":product.get("status","draft")})
    return rows

def order_list(db):
    expire(db)
    result=[]
    for order_id,created,status,expires,raw in db.execute("SELECT id,created,status,expires,data FROM test_orders ORDER BY created DESC,rowid DESC"):
        data=json.loads(raw)
        result.append({"id":order_id,"created":created,"status":status,"expires":expires,**data})
    return result

def create_order(db,data):
    lines=data.get("lines")
    if not isinstance(lines,list) or not 1<=len(lines)<=50:
        raise InventoryError("Add between 1 and 50 order lines.")
    expire(db);catalogue=products(db);clean=[];seen=set()
    for line in lines:
        product=catalogue.get(line.get("product_id"))
        if not product or product.get("status")!="published":
            raise InventoryError("Choose a published product.")
        key=line.get("sku","")
        if not isinstance(key,str) or (product["id"],key) in seen:
            raise InventoryError("Add a variant only once per order.")
        seen.add((product["id"],key));option=dict(slots(product)).get(key)
        if option is None:
            raise InventoryError("Choose a valid variant.")
        quantity=integer(line.get("quantity"),1,10000)
        if quantity>option.get("stock",0)-reserved(db,product["id"],key):
            raise InventoryError("Insufficient available stock for "+product["name"]+".")
        clean.append({"product_id":product["id"],"sku":key,"name":product["name"],"variant":(" / ".join(x for x in [option.get("colour"),option.get("size")] if x) if key else "Standard"),
                      "quantity":quantity,"unit_cents":unit_price(product),"returned":0})
    order_id="TEST-"+secrets.token_hex(5).upper()
    payload={"lines":clean,"total_cents":sum(l["quantity"]*l["unit_cents"] for l in clean),"refunded_cents":0}
    db.execute("INSERT INTO test_orders VALUES (?,?,?,?,?)",(order_id,now(),"pending",now()+900,json.dumps(payload)))
    return order_id

def change_status(db,data):
    expire(db)
    order_id=data.get("order_id");target=data.get("status")
    row=db.execute("SELECT status,data FROM test_orders WHERE id=?",(order_id,)).fetchone()
    if not row or target not in ["paid","failed","cancelled"]:
        raise InventoryError("Choose a valid test order and status.")
    current,raw=row;order=json.loads(raw)
    if current==target:
        return order_id  # Duplicate test payment notification is harmless.
    if current!="pending":
        raise InventoryError("Only a pending order can be completed, failed or cancelled.")
    if target=="paid":
        # Free this order's reservation inside this transaction before deducting.
        db.execute("UPDATE test_orders SET status='paid' WHERE id=?",(order_id,))
        for line in order["lines"]:
            stock_change(db,line["product_id"],line["sku"],-line["quantity"],"Test sale",order_id)
        db.execute("INSERT INTO order_events(created,order_id,kind,amount,data) VALUES (?,?,?,?,?)",(now(),order_id,"sale",order["total_cents"],json.dumps(order["lines"])))
    else:
        db.execute("UPDATE test_orders SET status=? WHERE id=?",(target,order_id))
    return order_id

def return_items(db,data):
    request_id=data.get("request_id")
    if not isinstance(request_id,str) or not 8<=len(request_id)<=100:
        raise InventoryError("A return reference is required.")
    row=db.execute("SELECT status,data FROM test_orders WHERE id=?",(data.get("order_id"),)).fetchone()
    if not row or row[0]!="paid":
        raise InventoryError("Returns require a paid test order.")
    order=json.loads(row[1]);refs=order.setdefault("return_references",[])
    if request_id in refs:
        return data["order_id"]
    index=integer(data.get("line"),0,len(order["lines"])-1)
    line=order["lines"][index];quantity=integer(data.get("quantity"),1)
    if quantity>line["quantity"]-line["returned"]:
        raise InventoryError("Return quantity exceeds items remaining on this order.")
    if type(data.get("restock")) is not bool:
        raise InventoryError("Choose whether to restock the return.")
    if data["restock"]:
        stock_change(db,line["product_id"],line["sku"],quantity,"Test return restocked",data["order_id"])
    amount=quantity*line["unit_cents"];line["returned"]+=quantity;order["refunded_cents"]+=amount;refs.append(request_id)
    event_line={**line,"quantity":quantity}
    db.execute("INSERT INTO order_events(created,order_id,kind,amount,data) VALUES (?,?,?,?,?)",(now(),data["order_id"],"refund",amount,json.dumps([event_line])))
    db.execute("UPDATE test_orders SET data=? WHERE id=?",(json.dumps(order),data["order_id"]))
    return data["order_id"]

def adjust(db,data):
    product_id=data.get("product_id");key=data.get("sku","")
    row=db.execute("SELECT data FROM products WHERE id=?",(product_id,)).fetchone()
    if not row:
        raise InventoryError("Choose a product.")
    option=dict(slots(json.loads(row[0]))).get(key)
    if option is None:
        raise InventoryError("Choose a valid variant.")
    count=integer(data.get("count"))
    reason=data.get("reason","")
    if not isinstance(reason,str) or not reason.strip() or len(reason)>200:
        raise InventoryError("Enter a reason for the stock count.")
    expire(db)
    if count<reserved(db,product_id,key):
        raise InventoryError("Count is below reserved stock. Resolve pending orders first.")
    stock_change(db,product_id,key,count-option.get("stock",0),"Stock count: "+reason.strip())
    return product_id

def date_range(start,end):
    try:
        after=int(datetime.strptime(start,"%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()) if start else 0
        before=int(datetime.strptime(end,"%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())+86400 if end else now()+1
    except (ValueError,TypeError):
        raise InventoryError("Choose valid report dates.")
    if after>=before:
        raise InventoryError("The end date must not be before the start date.")
    return after,before

def report(db,start="",end=""):
    after,before=date_range(start,end);gross=refunds=orders=units=returned=0;leaders={}
    for kind,amount,raw in db.execute("SELECT kind,amount,data FROM order_events WHERE created>=? AND created<? ORDER BY id",(after,before)):
        lines=json.loads(raw)
        if kind=="sale":
            gross+=amount;orders+=1;units+=sum(l["quantity"] for l in lines)
        else:
            refunds+=amount;returned+=sum(l["quantity"] for l in lines)
        for line in lines:
            key=line["product_id"]
            leader=leaders.setdefault(key,{"name":line["name"],"units":0,"net_cents":0})
            sign=1 if kind=="sale" else -1
            leader["units"]+=sign*line["quantity"];leader["net_cents"]+=sign*line["quantity"]*line["unit_cents"]
    stocks=listing(db)
    return {"gross_cents":gross,"refund_cents":refunds,"net_cents":gross-refunds,"paid_orders":orders,"units_sold":units,"units_returned":returned,
            "best_sellers":sorted(leaders.values(),key=lambda x:x["units"],reverse=True),
            "inventory":stocks,"low_stock":[x for x in stocks if x["low_stock"]],
            "ledger":[{"created":r[0],"product_id":r[1],"sku":r[2],"change":r[3],"reason":r[4],"order_id":r[5]} for r in db.execute("SELECT created,product_id,sku,change,reason,order_id FROM stock_ledger WHERE created>=? AND created<? ORDER BY id DESC",(after,before))],
            "timezone":"UTC","test_only":True}

def csv_report(data):
    stream=io.StringIO();writer=csv.writer(stream)
    def safe(value):
        value=str(value)
        return "'"+value if value.startswith(("=","+","-","@","\t","\r")) else value
    writer.writerow(["TEST DATA ONLY","Report timezone UTC"])
    writer.writerow(["Gross sales",f'{data["gross_cents"]/100:.2f}'])
    writer.writerow(["Refunds",f'{data["refund_cents"]/100:.2f}'])
    writer.writerow(["Net sales",f'{data["net_cents"]/100:.2f}'])
    writer.writerow(["Paid orders",data["paid_orders"]])
    writer.writerow([])
    writer.writerow(["Product","Variant","Stock on hand (current)","Reserved (current)","Available (current)"])
    for row in data["inventory"]:
        writer.writerow([safe(row["name"]),safe(row["variant"]),row["stock"],row["reserved"],row["available"]])
    writer.writerow([])
    writer.writerow(["Best sellers","Net units","Net revenue USD"])
    for row in data["best_sellers"]:
        writer.writerow([safe(row["name"]),row["units"],f'{row["net_cents"]/100:.2f}'])
    writer.writerow([])
    writer.writerow(["Stock movement UTC","Product ID","Variant key","Change","Reason","Test order"])
    for row in data["ledger"]:
        writer.writerow([datetime.fromtimestamp(row["created"],timezone.utc).isoformat(),safe(row["product_id"]),safe(row["sku"]),row["change"],safe(row["reason"]),safe(row["order_id"])])
    return stream.getvalue().encode("utf-8-sig")

def mutate(catalogue,action,data):
    if not isinstance(data,dict):
        raise InventoryError("Invalid request.")
    with catalogue.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if action=="orders":
            return create_order(db,data)
        if action=="status":
            return change_status(db,data)
        if action=="returns":
            return return_items(db,data)
        if action=="adjust":
            return adjust(db,data)
        raise InventoryError("Unknown stock action.")
