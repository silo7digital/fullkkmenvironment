"""Account onboarding runs in a disposable GitHub Actions database."""
import tempfile
import threading
from playwright.sync_api import sync_playwright
from backend.server import make_server

def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(directory,"temporary-owner-password",port=0)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        origin="http://127.0.0.1:"+str(server.server_port)
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                page=browser.new_page()
                page.goto(origin+"/admin.html")
                page.get_by_label("Admin password",exact=True).fill("temporary-owner-password")
                page.get_by_role("button",name="Sign in →",exact=True).click()
                page.get_by_role("link",name="Users →",exact=True).click()
                page.get_by_label("Name",exact=True).fill("Test administrator")
                page.get_by_label("Email",exact=True).fill("owner@example.com")
                page.get_by_role("button",name="Create invitation →",exact=True).click()
                page.get_by_role("link",name="Open secure setup link →",exact=True).wait_for()
                url=page.get_by_role("link",name="Open secure setup link →",exact=True).get_attribute("href")
                account=browser.new_page()
                account.goto(url)
                account.get_by_label("New password",exact=True).fill("new-test-account-password")
                account.get_by_label("Confirm password",exact=True).fill("new-test-account-password")
                account.get_by_role("button",name="Set password →",exact=True).click()
                account.get_by_text("Password saved. You can now sign in with your email and password.",exact=True).wait_for()
                account.get_by_role("link",name="Back to sign in →",exact=True).click()
                account.get_by_label("Email",exact=True).fill("owner@example.com")
                account.get_by_label("Admin password",exact=True).fill("new-test-account-password")
                account.get_by_role("button",name="Sign in →",exact=True).click()
                account.get_by_role("link",name="Users →",exact=True).wait_for()
                browser.close()
                print("Account browser journey passed: invite, outbox, setup and email login.")
        finally:
            server.shutdown();server.server_close();thread.join()
if __name__=="__main__":run()
