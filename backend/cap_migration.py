"""Restore the existing approved cap gallery and colourways, once, without resetting edits."""
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = "yhwh-cap-assets-v1"

def restore_cap(db):
    if db.execute("SELECT 1 FROM metadata WHERE key=?", (MARKER,)).fetchone():
        return False
    row = db.execute("SELECT data FROM products WHERE id='sample-3-0'").fetchone()
    if not row:
        return False
    product = json.loads(row[0])
    reference = next(p for p in json.loads((ROOT/"backend/seed.json").read_text()) if p["id"]=="sample-3-0")
    existing = product.get("images") or ([product["image"]] if product.get("image") else [])
    # Keep any user-supplied photos in their current order.
    restored = list(dict.fromkeys(existing + reference["images"]))
    if len(restored)>12:
        raise ValueError("Cap has custom photos. Review the gallery before importing its original 12 images.")
    if not product.get("variants"):
        if product.get("stock",0)!=0:
            raise ValueError("Cap has stock under Standard. Allocate it to colourways before restoring variants.")
        for status,raw in db.execute("SELECT status,data FROM test_orders WHERE status IN ('pending','paid')"):
            if any(line["product_id"]==product["id"] and line["sku"]=="" and (status=="pending" or line.get("returned",0)<line["quantity"]) for line in json.loads(raw)["lines"]):
                raise ValueError("Resolve the cap's Standard test orders before restoring its colourways.")
        product["variants"] = reference["variants"]
    else:
        for variant in product["variants"]:
            original = next((v for v in reference["variants"] if v["colour"]==variant.get("colour") and v["size"]==variant.get("size")),None)
            if original and not variant.get("image"):
                variant["image"]=original["image"]
    product["images"]=restored
    product["image"]=restored[0]
    product["revision"]=product.get("revision",0)+1
    db.execute("UPDATE products SET data=? WHERE id=?", (json.dumps(product), product["id"]))
    db.execute("INSERT INTO metadata VALUES (?,?)", (MARKER,"1"))
    return True

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--data-dir",default=str(ROOT/"backend/var"))
    args=parser.parse_args()
    path=Path(args.data_dir)/"catalogue.sqlite3"
    if not path.is_file():
        raise SystemExit("Catalogue database not found.")
    with sqlite3.connect(path) as db:
        db.execute("BEGIN IMMEDIATE")
        changed=restore_cap(db)
    print("Cap photos and colourways restored." if changed else "Cap data already restored.")
