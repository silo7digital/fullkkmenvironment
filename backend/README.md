# KKM custom backend prototype

This is our own product-management application: Python server, SQLite database, image files and custom HTML/JavaScript admin. There is no external CMS, Supabase, Shopify or third-party commerce account.

## Run in GitHub without downloading to the laptop

1. Open this repository's **custom-backend-prototype** branch.
2. Choose **Code → Codespaces → Create codespace on this branch**. Codespaces is development infrastructure, not an app backend provider. Check your included quota first; do not enable paid usage for this prototype. Nothing provisions a Codespace automatically.
3. In its browser terminal run: **python backend/server.py**
4. Enter a test-only admin password of at least 12 characters when prompted. It is not written into the repository.
5. Open the forwarded port 8000 from the **Ports** panel. Keep the port **Private**.
6. Add **/admin** to that development URL to manage products. The same URL's **/shop.html** reads published products from the custom backend.

Codespaces usage is subject to GitHub account allowances. Permanent hosting is intentionally undecided. Do not install or run this on the user's laptop.

## What works

- Staff password sign-in, expiring HttpOnly/SameSite cookie, CSRF protection, login attempt limit.
- Add/edit products, description, USD price, stock, collection, format and multiple categories.
- Upload PNG/JPEG/WebP photos (5 MB each, 12 per product); select images for colour/size variants.
- Draft and published status. Only published records appear through the public catalogue API.
- Real SQLite and image file persistence across server restarts in the same workspace.
- Shop catalogue and detail dialog use saved data. GitHub Pages retains its static mock catalogue.
- Existing cap detail page and test cart are a separate approved demo, and still use their existing fixed data. They are not yet an inventory or order system.

Home + Gifts has no navigation option; its existing placeholder entries remain in All until reclassified. No real product information, pricing, payments, customer data, fulfilment or inventory commitments should be entered.

## Storage and limits

Runtime data lives in **backend/var/** (ignored by Git), not in commits or GitHub Pages. Restarting keeps it; deleting the Codespace deletes it unless explicitly backed up first. This is not a production backup system. The first start imports the existing placeholder catalogue once. A host migration will require copying the SQLite database and uploads together.

The admin password is chosen each server start; sessions are invalidated on restart. This first prototype has one staff role, not staff account management, password recovery or an audit trail. Uploaded images are signature checked, not processed into thumbnails or fully decoded; production needs image decoding/re-encoding and resource limits.

Python's built-in HTTP server is used only for development. Production needs a hardened application server/reverse proxy, HTTPS, Secure cookies, durable volumes, backup/restore, staff account lifecycle and further review. Set **KKM_SECURE_COOKIE=1** behind HTTPS. No public backend deployment has been performed.

## Verification

GitHub Actions runs API/integration checks and a real Chromium journey: sign in, upload an image, save a draft, publish, load it through the shop, open details, reload and sign out. Test storage is disposable on the runner. See the **Custom backend checks** workflow.

API tests: **python -m unittest backend.test_server -v**
