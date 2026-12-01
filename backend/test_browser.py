"""Runs only in the temporary GitHub Actions runner, never on the user's laptop."""
import base64
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import sync_playwright
from backend.server import make_server

def run():
    with tempfile.TemporaryDirectory() as directory:
        server=make_server(directory,"browser-test-password",port=0)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        origin="http://127.0.0.1:"+str(server.server_port)
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch()
                context=browser.new_context()
                page=context.new_page()
                page.goto(origin+"/admin")
                page.get_by_label("Admin password").fill("browser-test-password")
                page.get_by_role("button",name="Sign in →").click()
                page.locator("#dashboard").wait_for(state="visible")
                page.locator('#list details[data-category="Headwear"] summary').click()
                page.get_by_role('button',name='YHWH · Signature Cap · published',exact=True).click()
                assert page.locator('#photos img').count()==12
                assert page.locator('#variants .variant').count()==6
                colours=page.locator('#variants [data-field="colour"]').evaluate_all('(inputs)=>inputs.map(input=>input.value)')
                assert colours==['White','Black','Pink','Red','Baby Blue','Black with Red YHWH']
                assert all(page.locator('#variants select').nth(i).input_value() for i in range(6))
                assert page.locator('#variants .variant-preview:not([hidden])').count()==6
                assigned=page.locator('#variants select').evaluate_all('(items)=>items.map(item=>item.value)')
                assert page.locator('#variants .variant-preview').evaluate_all('(items)=>items.map(item=>item.getAttribute("src"))')==assigned
                original=page.locator('#photos img').evaluate_all('(items)=>items.map(item=>item.getAttribute("src"))')
                page.locator('#photos .photo').nth(0).drag_to(page.locator('#photos .photo').nth(2))
                expected=original[1:3]+original[:1]+original[3:]
                assert page.locator('#photos img').evaluate_all('(items)=>items.map(item=>item.getAttribute("src"))')==expected
                assert page.locator('#variants select').evaluate_all('(items)=>items.map(item=>item.value)')==assigned
                page.get_by_role('button',name='Save product →').click()
                page.get_by_text('Product saved and published to the development shop.',exact=True).wait_for()
                page.reload()
                page.locator('#dashboard').wait_for(state='visible')
                page.locator('#list details[data-category="Headwear"] summary').click()
                page.get_by_role('button',name='YHWH · Signature Cap · published',exact=True).click()
                assert page.locator('#photos img').evaluate_all('(items)=>items.map(item=>item.getAttribute("src"))')==expected
                assert page.locator('#variants select').evaluate_all('(items)=>items.map(item=>item.value)')==assigned
                cap=context.new_page()
                cap.goto(origin+'/yhwh-cap.html')
                cap.locator('.thumbnails[data-saved-order="true"]').wait_for()
                assert cap.locator('.thumbnails img').evaluate_all('(items)=>items.map(item=>item.getAttribute("src"))')==expected
                assert cap.locator('#main-photo').get_attribute('src')==expected[0]
                cap.locator('#purchase select[name="colour"]').select_option('Black')
                assert cap.locator('#main-photo').get_attribute('src')==assigned[1]
                cap.locator('#purchase select[name="colour"]').select_option('White')
                assert cap.get_by_role('button',name='Out of stock',exact=True).is_disabled()
                assert 'Out of stock' in cap.locator('#purchase select[name="colour"]').inner_text()
                cap.close()
                # Fixture stock exists only in the disposable Actions database.
                page.locator('#variants [data-field="stock"]').nth(1).fill('3')
                page.get_by_role('button',name='Save product →').click()
                page.get_by_text('Product saved and published to the development shop.',exact=True).wait_for()
                customer=browser.new_context()
                purchase=customer.new_page()
                purchase.goto(origin+'/yhwh-cap.html')
                purchase.locator('#purchase select[name="colour"]').select_option('Black')
                purchase.get_by_role('button',name='Add to demo cart →',exact=True).click()
                purchase.get_by_role('link',name='View cart',exact=True).click()
                purchase.get_by_role('button',name='Proceed to test checkout →',exact=True).click()
                purchase.get_by_text('Ready to place a test order. No payment will be taken.',exact=True).wait_for()
                purchase.get_by_role('button',name='Place test order →',exact=True).click()
                purchase.get_by_role('heading',name='Test order confirmed',exact=True).wait_for()
                reference=purchase.locator('#order-reference').inner_text().split(': ')[1]
                purchase.reload()
                purchase.get_by_role('heading',name='Test order confirmed',exact=True).wait_for()
                audit=page.request.get(origin+'/api/admin/orders').json()['orders']
                assert next(order for order in audit if order['id']==reference)['status']=='paid'
                stocks=page.request.get(origin+'/api/admin/inventory').json()['inventory']
                assert next(row for row in stocks if row['product_id']=='sample-3-0' and row['variant']=='Black / One size')['stock']==2
                customer.close()
                # Restore the existing editor-report fixture independently of this sale.
                page.request.post(origin+'/api/admin/returns',data={'order_id':reference,'line':0,'quantity':1,'restock':True,'request_id':'browser-checkout-return'},headers={'X-CSRF-Token':page.request.get(origin+'/api/admin/session').json()['csrf']})
                page.reload()
                page.locator('#dashboard').wait_for(state='visible')
                page.locator('#list details[data-category="Headwear"] summary').click()
                page.get_by_role('button',name='YHWH · Signature Cap · published',exact=True).click()
                page.locator('#variants select').first.select_option(original[1])
                assert page.locator('#variants .variant-preview').first.get_attribute('src')==original[1]
                page.once('dialog',lambda dialog:dialog.accept())
                page.get_by_role('button',name='New product +',exact=True).click()
                page.get_by_label("Product name",exact=True).fill("Browser test journal")
                page.get_by_label("Description",exact=True).fill("Mock journal loaded using our custom admin.")
                page.get_by_label("Price (USD)").fill("19.50")
                page.get_by_label("Stock quantity").fill("8")
                page.get_by_label("Format",exact=True).select_option("Book")
                page.get_by_label("Subcategory",exact=True).select_option("Journal")
                page.get_by_label("Books",exact=True).check()
                page.get_by_label("Limited Editions",exact=True).check()
                page.get_by_label("Status",exact=True).select_option("draft")
                png=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j6hcAAAAASUVORK5CYII=")
                page.locator("#upload").set_input_files({"name":"test.png","mimeType":"image/png","buffer":png})
                page.get_by_text("Images uploaded. Save the product to apply them.",exact=True).wait_for()
                page.get_by_role("button",name="Save product →").click()
                page.get_by_text("Draft saved. It is hidden from the development shop.",exact=True).wait_for()
                shop=context.new_page()
                shop.goto(origin+"/shop.html?category=Limited%20Editions")
                shop.get_by_text("No products match these filters. Clear filters to see the catalogue.",exact=True).wait_for()
                assert shop.get_by_role("heading",name="Browser test journal",exact=True).count()==0
                page.get_by_label("Status",exact=True).select_option("published")
                page.get_by_role("button",name="Save product →").click()
                page.get_by_text("Product saved and published to the development shop.",exact=True).wait_for()
                shop.reload()
                shop.get_by_role("heading",name="Browser test journal",exact=True).wait_for()
                assert shop.locator(".product img").count()==1
                assert shop.locator(".product .price").inner_text()=="$19.50"
                shop.get_by_role("button",name="View details →").click()
                shop.get_by_role("dialog").wait_for()
                assert "Mock journal loaded using our custom admin." in shop.locator("#detail-description").inner_text()
                page.reload()
                page.locator('#dashboard').wait_for(state="visible")
                page.locator('#search').fill('Browser test journal')
                groups=page.locator('#list details')
                assert groups.count()==2
                assert page.locator('#list summary').all_text_contents()==['Limited Editions','Books']
                page.locator('details[data-category="Books"]').get_by_role("button",name="Browser test journal · published").click()
                assert page.locator('details[data-category="Books"]').get_attribute('open') is not None
                assert page.get_by_label("Product name",exact=True).input_value()=="Browser test journal"
                assert page.get_by_label("Format",exact=True).input_value()=="Book"
                assert page.get_by_label("Subcategory",exact=True).input_value()=="Journal"

                page.locator('#taxonomy-manager summary').click()
                page.locator('#new-format-name').fill('Test category')
                page.get_by_role('button',name='Add category +',exact=True).click()
                page.locator('#taxonomy-message').get_by_text('Added Test category.',exact=True).wait_for()
                page.locator('#new-subcategory-name').fill('Test subcategory')
                page.get_by_role('button',name='Add subcategory +',exact=True).click()
                page.locator('#taxonomy-message').get_by_text('Added Test subcategory.',exact=True).wait_for()
                assert page.get_by_label('Format',exact=True).input_value()=='Book'
                page.once('dialog',lambda dialog:dialog.accept())
                page.get_by_role('button',name='Remove subcategory',exact=True).click()
                page.locator('#taxonomy-message').get_by_text('Removed Test subcategory.',exact=True).wait_for()
                page.once('dialog',lambda dialog:dialog.accept())
                page.get_by_role('button',name='Remove category',exact=True).click()
                page.locator('#taxonomy-message').get_by_text('Removed Test category.',exact=True).wait_for()


                stock_page=context.new_page()
                stock_page.goto(origin+'/inventory.html')
                stock_page.locator('#app').wait_for(state='visible')
                stock_page.locator('#order-form').locator('..').locator('summary').click()
                stock_page.locator('#order-item').select_option(label='Browser test journal · Standard · 8 available')
                stock_page.locator('#order-quantity').fill('2')
                stock_page.get_by_role('button',name='Create test reservation →',exact=True).click()
                stock_page.get_by_text('Test reservation created. Open the order below to record its payment status.',exact=True).wait_for()
                stock_page.locator('#orders summary').first.click()
                stock_page.get_by_role('button',name='Mark test payment successful',exact=True).click()
                stock_page.get_by_text('Test sale recorded. Stock deducted.',exact=True).wait_for()
                assert '$39.00' in stock_page.locator('#summary').inner_text()
                stock_page.locator('#orders summary').first.click()
                stock_page.get_by_label('Return quantity',exact=True).fill('1')
                stock_page.get_by_role('button',name='Record test return',exact=True).click()
                stock_page.get_by_text('Test return recorded.',exact=True).wait_for()
                assert '$19.50' in stock_page.locator('#summary').inner_text()
                stock_page.locator('#count-form').locator('..').locator('summary').click()
                stock_page.locator('#count-item').select_option(label='Browser test journal · Standard · 7 available')
                stock_page.get_by_label('Counted quantity',exact=True).fill('4')
                stock_page.get_by_label('Reason',exact=True).fill('Browser stocktake test')
                stock_page.get_by_role('button',name='Save stock count →',exact=True).click()
                stock_page.get_by_text('Stock count saved.',exact=True).wait_for()
                assert stock_page.locator('#stock summary').all_text_contents()[:3]==['New Releases','Limited Editions','Sale Items']
                stock_page.locator('#low-stock details[data-category="Books"] summary').click()
                assert 'Browser test journal · Standard · 4 available' in stock_page.locator('#low-stock').inner_text()
                stock_page.locator('#sellers details[data-category="Books"] summary').click()
                assert 'Browser test journal' in stock_page.locator('#sellers').inner_text()
                stock_page.close()

                page.get_by_role("button",name="Sign out").click()
                page.locator("#login").wait_for(state="visible")
                browser.close()
                print("Browser journey passed: login, image upload, save draft, publish, catalogue filter, details and reload.")
        finally:
            server.shutdown();server.server_close();worker.join()

if __name__=="__main__":
    run()
