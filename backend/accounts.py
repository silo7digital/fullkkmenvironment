"""Local account invitations and test-only email outbox."""
import hashlib
import hmac
import json
import re
import secrets
import time

class AccountError(ValueError): pass
ROLES={"administrator","manager","viewer"}
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def password_hash(password,salt):
    if not isinstance(password,str) or not 12<=len(password)<=1024:
        raise AccountError("Choose a password of 12 to 1024 characters.")
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def email(value):
    if not isinstance(value,str) or len(value)>254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",value):
        raise AccountError("Enter a valid email address.")
    return value.strip().lower()
def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS staff_users (id TEXT PRIMARY KEY,email TEXT UNIQUE,name TEXT,role TEXT,active INTEGER,password TEXT,salt TEXT,version INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS staff_tokens (token TEXT PRIMARY KEY,user_id TEXT,kind TEXT,expires INTEGER,used INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS staff_outbox (id INTEGER PRIMARY KEY,created INTEGER,user_id TEXT,kind TEXT,token TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS staff_audit (id INTEGER PRIMARY KEY,created INTEGER,user_id TEXT,action TEXT)")
def public(row):
    return dict(zip(["id","email","name","role","active"],row[:5]))
def actor(db,user_id):
    row=db.execute("SELECT id,email,name,role,active,password,salt,version FROM staff_users WHERE id=?",(user_id,)).fetchone()
    return row
def bootstrap(db):
    return not db.execute("SELECT 1 FROM staff_users WHERE role='administrator' AND active=1 AND password!=''").fetchone()
def token(db,user_id,kind):
    db.execute("UPDATE staff_tokens SET used=1 WHERE user_id=? AND used=0",(user_id,))
    value=secrets.token_urlsafe(32)
    db.execute("INSERT INTO staff_tokens VALUES (?,?,?,?,0)",(digest(value),user_id,kind,int(time.time())+(172800 if kind=="invite" else 3600)))
    db.execute("INSERT INTO staff_outbox(created,user_id,kind,token) VALUES (?,?,?,?)",(int(time.time()),user_id,kind,value))
def manage(catalogue,data,current):
    if not isinstance(data,dict): raise AccountError("Invalid account request.")
    action=data.get("action")
    with catalogue.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if action=="invite":
            address=email(data.get("email"))
            name=data.get("name","").strip()
            role=data.get("role")
            if not name or len(name)>100 or role not in ROLES: raise AccountError("Enter a name and access level.")
            if current=="bootstrap" and role!="administrator" and bootstrap(db):
                raise AccountError("Invite your own administrator account first.")
            if db.execute("SELECT 1 FROM staff_users WHERE email=?",(address,)).fetchone(): raise AccountError("This email already has an account. Use resend or reset instead.")
            user_id=secrets.token_hex(12)
            db.execute("INSERT INTO staff_users VALUES (?,?,?,?,1,'','',1)",(user_id,address,name,role))
            token(db,user_id,"invite")
        elif action in ["resend","reset","deactivate","activate","role"]:
            user_id=data.get("user_id");row=actor(db,user_id)
            if not row: raise AccountError("Choose an existing user.")
            if action in ["deactivate","role"]:
                target=data.get("role") if action=="role" else row[3]
                if target not in ROLES: raise AccountError("Choose a valid access level.")
                if user_id==current: raise AccountError("Another administrator must change your own access.")
                if row[3]=="administrator" and row[4] and row[5] and (action=="deactivate" or target!="administrator"):
                    if db.execute("SELECT count(*) FROM staff_users WHERE role='administrator' AND active=1 AND password!=''").fetchone()[0]<=1:
                        raise AccountError("Keep at least one active administrator.")
                db.execute("UPDATE staff_users SET role=?,active=?,version=version+1 WHERE id=?",(target,0 if action=="deactivate" else row[4],user_id))
                db.execute("UPDATE staff_tokens SET used=1 WHERE user_id=?",(user_id,))
            elif action=="activate":
                db.execute("UPDATE staff_users SET active=1,version=version+1 WHERE id=?",(user_id,))
                if not row[5]: token(db,user_id,"invite")
            else:
                if not row[4]: raise AccountError("Activate this account first.")
                token(db,user_id,"reset" if row[5] else "invite")
        else: raise AccountError("Choose a valid account action.")
        db.execute("INSERT INTO staff_audit(created,user_id,action) VALUES (?,?,?)",(int(time.time()),current,action+" user "+user_id))
def listing(catalogue):
    with catalogue.connect() as db:
        users=[{**public(row),"setup":bool(row[5])} for row in db.execute("SELECT id,email,name,role,active,password FROM staff_users ORDER BY rowid")]
        outbox=[]
        for message_id,created,user_id,kind,value in db.execute("SELECT id,created,user_id,kind,token FROM staff_outbox ORDER BY id DESC LIMIT 100"):
            match=db.execute("SELECT expires FROM staff_tokens WHERE token=? AND used=0",(digest(value),)).fetchone()
            if match and match[0]>time.time():
                user=next((u for u in users if u["id"]==user_id),None)
                if user: outbox.append({"id":message_id,"created":created,"name":user["name"],"email":user["email"],"kind":kind,"expires":match[0],"link":"/account-setup.html#"+value})
        audit=[dict(zip(["created","user","action"],row)) for row in db.execute("SELECT a.created,coalesce(u.name,a.user_id),a.action FROM staff_audit a LEFT JOIN staff_users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 100")]
        return {"users":users,"outbox":outbox,"audit":audit,"test_only":True}
def accept(catalogue,data):
    if not isinstance(data,dict) or not isinstance(data.get("token"),str): raise AccountError("This link is invalid or expired.")
    value=digest(data["token"])
    with catalogue.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT user_id FROM staff_tokens WHERE token=? AND used=0 AND expires>?",(value,int(time.time()))).fetchone()
        user=actor(db,row[0]) if row else None
        if not user or not user[4]: raise AccountError("This link is invalid or expired. Ask for a new invitation or reset.")
        salt=secrets.token_hex(16);hashed=password_hash(data.get("password"),salt)
        db.execute("UPDATE staff_users SET password=?,salt=?,version=version+1 WHERE id=?",(hashed,salt,user[0]))
        db.execute("UPDATE staff_tokens SET used=1 WHERE user_id=?",(user[0],))
        db.execute("INSERT INTO staff_audit(created,user_id,action) VALUES (?,?,?)",(int(time.time()),user[0],"Password set using one-time link"))
def authenticate(catalogue,address,password):
    address=email(address)
    with catalogue.connect() as db:
        row=db.execute("SELECT id,email,name,role,active,password,salt,version FROM staff_users WHERE email=?",(address,)).fetchone()
    salt=row[6] if row and row[6] else "00"*16
    attempt=password_hash(password,salt)
    if not row or not row[4] or not row[5] or not hmac.compare_digest(attempt,row[5]): return None
    return row
def forgot(catalogue,data):
    address=email(data.get("email")) if isinstance(data,dict) else ""
    with catalogue.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT id FROM staff_users WHERE email=? AND active=1 AND password!=''",(address,)).fetchone()
        if row: token(db,row[0],"reset")
