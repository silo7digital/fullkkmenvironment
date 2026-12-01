import json
import sqlite3
import unittest
from backend.test_server import BackendTest

class AccountsTest(unittest.TestCase):
    setUp=BackendTest.setUp
    tearDown=BackendTest.tearDown
    request=BackendTest.request
    login=BackendTest.login
    product=BackendTest.product
    def invite(self,role="administrator",address="owner@example.com"):
        self.assertEqual(self.request("POST","/api/admin/users",{"action":"invite","name":"Test user","email":address,"role":role})[0],200)
        return self.request("GET","/api/admin/users")[1]["outbox"][0]["link"].split("#")[1]
    def accept(self,token):
        return self.request("POST","/api/account/accept",{"token":token,"password":"new-account-password-123"},False)[0]
    def sign_in(self,address):
        status,data,headers=self.request("POST","/api/admin/login",{"email":address,"password":"new-account-password-123"})
        self.assertEqual(status,200);self.csrf=data["csrf"]
        self.cookie=next(v for k,v in headers if k.lower()=="set-cookie").split(";")[0]
        return data
    def test_owner_invite_single_use_roles_and_revocation(self):
        self.login();token=self.invite()
        self.assertEqual(self.accept(token),200)
        self.assertEqual(self.accept(token),400)
        self.assertEqual(self.sign_in("owner@example.com")["role"],"administrator")
        owner_cookie,owner_csrf=self.cookie,self.csrf
        viewer_token=self.invite("viewer","viewer@example.com")
        self.assertEqual(self.accept(viewer_token),200)
        viewer_id=next(u["id"] for u in self.request("GET","/api/admin/users")[1]["users"] if u["email"]=="viewer@example.com")
        self.sign_in("viewer@example.com")
        viewer_cookie,viewer_csrf=self.cookie,self.csrf
        self.assertEqual(self.request("GET","/api/admin/products")[0],200)
        self.assertEqual(self.request("POST","/api/admin/products",self.product())[0],403)
        self.assertEqual(self.request("GET","/api/admin/users")[0],403)
        self.cookie,self.csrf=owner_cookie,owner_csrf
        self.assertEqual(self.request("POST","/api/admin/users",{"action":"deactivate","user_id":viewer_id})[0],200)
        self.cookie,self.csrf=viewer_cookie,viewer_csrf
        self.assertEqual(self.request("GET","/api/admin/products")[0],401)
        self.assertEqual(self.request("POST","/api/admin/login",{"password":self.password})[0],401)
    def test_expired_resend_reset_and_manager(self):
        self.login();old=self.invite()
        user_id=self.request("GET","/api/admin/users")[1]["users"][0]["id"]
        self.request("POST","/api/admin/users",{"action":"resend","user_id":user_id})
        self.assertEqual(self.accept(old),400)
        token=self.request("GET","/api/admin/users")[1]["outbox"][0]["link"].split("#")[1]
        with sqlite3.connect(self.temp.name+"/catalogue.sqlite3") as db: db.execute("UPDATE staff_tokens SET expires=0")
        self.assertEqual(self.accept(token),400)
        self.request("POST","/api/admin/users",{"action":"resend","user_id":user_id})
        token=self.request("GET","/api/admin/users")[1]["outbox"][0]["link"].split("#")[1]
        self.assertEqual(self.accept(token),200)
        self.sign_in("owner@example.com")
        manager=self.invite("manager","manager@example.com")
        self.assertEqual(self.accept(manager),200)
        self.assertEqual(self.request("POST","/api/admin/users",{"action":"deactivate","user_id":user_id})[0],400)
        self.assertEqual(self.request("POST","/api/account/forgot",{"email":"owner@example.com"},False)[0],200)
        reset=self.request("GET","/api/admin/users")[1]["outbox"][0]["link"].split("#")[1]
        self.assertEqual(self.accept(reset),200)
        self.assertEqual(self.request("GET","/api/admin/products")[0],401)
        self.sign_in("manager@example.com")
        self.assertEqual(self.request("POST","/api/admin/products",self.product())[0],201)
        self.assertEqual(self.request("POST","/api/admin/users",{"action":"invite"})[0],403)

if __name__=="__main__":unittest.main()
