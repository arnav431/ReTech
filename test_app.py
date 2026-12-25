import os
import re
import unittest
from unittest.mock import patch
import time

os.environ.update(APP_ENV="development", DATABASE_URL=os.getenv("TEST_DATABASE_URL", "sqlite://"))
from app import app, db, Account


class Marketplace(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, CHECK_FIREBASE=False)
        self.enterContext(patch.dict(app.config["FIREBASE_WEB"], projectId="demo-retech", apiKey="test"))
        self.verified = True

        def firebase(method, api_key, **fields):
            if method == "sendOobCode":
                return {"email": fields["idToken"]}
            return {"localId": fields["email"], "idToken": fields["email"]}

        def decode(token, *args, **kwargs):
            return dict(sub=token, email=token, auth_time=int(time.time()), email_verified=self.verified,
                        firebase={"sign_in_provider": "password"})

        self.firebase = self.enterContext(patch("app.firebase_request", side_effect=firebase))
        self.enterContext(patch("app.verify_firebase_token", side_effect=decode))
        self.assertEqual(app.test_cli_runner().invoke(args=["init-db"]).exit_code, 0)
        self.client = app.test_client()

    def token(self, path="/login"):
        return re.search('name="csrf_token" value="([^"]+)"', self.client.get(path).text)[1]

    def account(self, name):
        from uuid import uuid4
        name += uuid4().hex[:10]
        form = dict(username=name, password="a long test password", csrf_token=self.token())
        result = self.client.post("/signup", data=dict(form, email=name+"@example.org",
                                  confirm_password=form["password"], terms="on"))
        self.assertEqual(result.status_code, 303)
        with app.app_context():
            self.assertNotEqual(Account.query.filter_by(username=name).one().password_hash, form["password"])
        self.assertEqual(self.client.post("/login", data=form).status_code, 302)
        return {"X-CSRFToken": self.token("/shop")}

    def test_access(self):
        self.assertEqual(self.client.get("/readyz").status_code, 200)
        self.assertEqual(self.client.get("/api/products").status_code, 401)
        self.assertEqual(self.client.get("/src/templates/shop.html").status_code, 404)
        self.assertEqual(self.client.post("/signup").status_code, 400)
        self.assertEqual(self.client.post("/login", data=dict(username="root", password="root",
                         csrf_token=self.token())).status_code, 401)

    def test_description(self):
        self.client.environ_base["REMOTE_ADDR"] = "192.0.2.10"
        headers = self.account("writer")
        path = "/api/generate-specs"
        data = {"model": "Pixel 8", "condition": "Good", "description": "private notes"}
        self.assertIn('id="basic-draft"', self.client.get("/sell").text)
        with patch("app.GEMINI_API_KEY", None):
            self.assertEqual(self.client.post(path, json=data, headers=headers).status_code, 503)
        with patch("app.GEMINI_API_KEY", "test"), patch("app.CSE_ID", None), \
                patch("app.search_specs") as search, patch("app.genai.Client") as client:
            generate = client.return_value.__enter__.return_value.models.generate_content
            generate.return_value.text = '{"summary":"Pixel 8 in good condition.","display":"OLED","ram":"8 GB","front":"NONE","gpu":" N/A ","rear":null}'
            response = self.client.post(path, json=data, headers=headers)
            self.assertIn("Specifications\n- Screen: OLED\n- RAM: 8 GB", response.json["description"])
            self.assertEqual(response.json["specs"]["specs"]["ram"], "8 GB")
            self.assertEqual(set(response.json["specs"]["specs"]), {"display", "ram"})
            self.assertNotIn("NONE", response.json["description"])
            listing = dict(data, description=response.json["description"], category="smartphone",
                           brand="Google", expected_price="23000")
            saved = self.client.post("/api/submit-listing", headers=headers, json=listing)
            product = self.client.get("/api/products/" + saved.json["product_id"]).json["product"]
            self.assertEqual(product["description"], listing["description"])
            self.assertNotIn("private notes", generate.call_args.kwargs["contents"])
            search.assert_not_called()
            from google.genai.errors import ClientError
            generate.side_effect = ClientError(400, {"error": {"message": "API_KEY_INVALID"}})
            response = self.client.post(path, json=data, headers=headers)
            self.assertIn("rejected", response.json["message"])

    def test_listing_editor(self):
        from io import BytesIO
        from PIL import Image
        def photo(width):
            buf = BytesIO()
            Image.new("RGB", (width, 100)).save(buf, "PNG")
            buf.seek(0)
            return buf, "device.png"

        seller = self.client
        seller.environ_base["REMOTE_ADDR"] = "192.0.2.30"
        headers = self.account("editor")
        fields = dict(model="Pixel 8", expected_price="400", brand="google", condition="good",
                      description="Good condition\n\nSpecifications\n- RAM: 8GB\n- Graphics: NONE",
                      category="smartphone", storage="256GB")
        key = seller.post("/api/submit-listing", headers=headers,
                          data=dict(fields, photo=[photo(110), photo(120)])).json["product_id"]
        page = f"/listings/{key}/edit"
        path = f"/api/products/{key}"
        edit = path + "/edit"
        self.assertIn(page, seller.get("/sell-history").text)
        self.assertIn(page, seller.get("/product/" + key).text)
        html = seller.get(page).text
        self.assertIn(edit, html)
        self.assertIn("Save changes", html)
        self.assertNotIn("Graphics: NONE", html)
        self.client = app.test_client()
        self.client.environ_base["REMOTE_ADDR"] = "192.0.2.31"
        buyer = self.account("viewer")
        self.assertEqual(self.client.get(page).status_code, 404)
        self.assertEqual(self.client.post(edit, headers=buyer, json=fields).status_code, 404)
        fields.update(model="Pixel 8 Pro", expected_price="350.25", color="black")
        def save(**changes):
            return seller.post(edit, headers=headers, data=dict(fields, **changes),
                               content_type="multipart/form-data")
        self.assertEqual(save(keep_photos="[3]").status_code, 400)
        self.assertEqual(save(keep_photos="[1]", photo=photo(130), main_photo="1").status_code, 200)
        def current():
            return seller.get(path).json["product"]
        item = current()
        self.assertEqual((item["name"], item["price"], item["specs"]["color"]), ("Pixel 8 Pro", 350.25, "black"))
        self.assertEqual([Image.open(BytesIO(seller.get(url).data)).width for url in item["photos"]], [130, 120])
        self.assertEqual(save(keep_photos="[]").status_code, 409)
        self.assertEqual(save(revision=item["revision"], main_photo="1").status_code, 200)
        self.assertEqual(Image.open(BytesIO(seller.get(current()["image"]).data)).width, 120)
        self.assertEqual(save(revision=current()["revision"], keep_photos="[]").status_code, 200)
        self.assertEqual(current()["image"], "/src/images/ghost.png")
        self.assertEqual(seller.get(item["image"]).status_code, 404)
        seller.post(f"/listings/{key}/sold", headers=headers)
        self.assertEqual(seller.get(page).status_code, 404)
        self.assertEqual(save().status_code, 404)

    def test_marketplace(self):
        seller = self.client
        headers = self.account("seller")
        self.assertIn('id="listing"', seller.get("/sell").text)
        data = dict(model="Pixel", brand="Google", description="Barely used", category="smartphone", condition="good")
        from io import BytesIO
        from PIL import Image
        def upload(buf):
            return seller.post("/api/submit-listing", headers=headers,
                               data=dict(data, expected_price="300.55", photo=(buf, "device.png")))
        self.assertEqual(upload(BytesIO(b"invalid")).status_code, 400)
        buf = BytesIO()
        Image.new("RGB", (1200, 600)).save(buf, "PNG")
        buf.seek(0)
        created = upload(buf)
        self.assertEqual(created.status_code, 201)
        photo_listing = "/api/products/" + created.json["product_id"]
        url = seller.get(photo_listing).json["product"]["image"]
        picture = seller.get(url)
        self.assertEqual(picture.mimetype, "image/jpeg")
        self.assertEqual(Image.open(BytesIO(picture.data)).size, (1024, 512))
        self.assertIn(url, seller.get("/api/products").text)
        self.assertEqual(seller.delete(photo_listing, headers=headers).status_code, 200)
        self.assertEqual(seller.get(url).status_code, 404)
        def gallery(main, count):
            files = []
            for i in range(count):
                buf = BytesIO()
                Image.new("RGB", (100 + i, 100)).save(buf, "PNG")
                buf.seek(0)
                files.append((buf, f"photo{i}.png"))
            return seller.post("/api/submit-listing", headers=headers,
                               data=dict(data, expected_price="300.55", photo=files, main_photo=str(main)))
        self.assertEqual(gallery(2, 2).status_code, 400)
        self.assertEqual(gallery(0, 7).status_code, 400)
        gallery_id = gallery(2, 6).json["product_id"]
        gallery_path = "/api/products/" + gallery_id
        item = seller.get(gallery_path).json["product"]
        self.assertEqual(item["image"], item["photos"][0])
        self.assertEqual([Image.open(BytesIO(seller.get(src).data)).width for src in item["photos"]],
                         [102, 100, 101, 103, 104, 105])
        self.assertIn("Show photo 6 of 6", seller.get("/product/" + gallery_id).text)
        self.assertEqual(seller.delete(gallery_path, headers=headers).status_code, 200)
        self.assertEqual(seller.get(item["photos"][1]).status_code, 404)
        for price in ("NaN", "-1", "1.123"):
            self.assertEqual(seller.post("/api/products", json=dict(data, price=price), headers=headers).status_code, 400)
        result = seller.post("/api/submit-listing", headers=headers, json=dict(data, expected_price="300.55"))
        self.assertEqual(result.status_code, 201)
        key = result.json["product_id"]
        path = "/api/products/" + key
        self.assertIn("Remove my listing", seller.get("/product/"+key).text)
        self.client = app.test_client()
        buyer = self.account("buyer")
        self.assertEqual(self.client.get(path).json["product"]["price"], 300.55)
        self.assertEqual(self.client.delete(path, headers=buyer).status_code, 404)
        self.assertEqual(seller.delete(path, headers=headers).status_code, 200)
        self.assertEqual(seller.get(path).status_code, 404)
        self.assertEqual(seller.post("/logout", headers=headers).status_code, 302)
        self.assertEqual(seller.get("/api/products").status_code, 401)

    def test_google(self):
        from unittest.mock import patch
        from uuid import uuid4
        uid = uuid4().hex
        claims = dict(sub=uid, email=uid+"@example.org", email_verified=True,
                      firebase={"sign_in_provider": "google.com"})
        for page in ("/login", "/signup"):
            self.assertEqual(self.client.get(page).text.count("Continue with Google"), 1)

        def signin():
            return self.client.post("/auth/google", headers={"X-CSRFToken": self.token()},
                                    json={"idToken": "test"})

        with patch.dict(app.config["FIREBASE_WEB"], projectId="test-project"), patch("app.verify_firebase_token") as verify:
            verify.side_effect = ValueError()
            self.assertEqual(signin().status_code, 401)
            verify.side_effect = None
            verify.return_value = dict(claims, email_verified=False)
            self.assertEqual(signin().status_code, 401)
            verify.return_value = dict(claims, firebase={"sign_in_provider": "password"})
            self.assertEqual(signin().status_code, 401)
            claims["picture"] = "https://lh3.googleusercontent.com/test"
            verify.return_value = claims
            self.assertEqual(signin().status_code, 200)
            self.assertEqual(verify.call_args.kwargs["audience"], "test-project")
            from io import BytesIO
            from PIL import Image
            page = self.client.get("/edit-profile").text
            self.assertIn(claims["picture"], page)
            username = re.search('name="username" value="([^"]+)"', page)[1]

            def save(**fields):
                return self.client.post("/edit-profile", data=dict(username=username, **fields),
                                        headers={"X-CSRFToken": self.token("/shop")})

            self.assertEqual(save(picture=(BytesIO(b"invalid"), "bad.png")).status_code, 400)
            buf = BytesIO()
            Image.frombytes("RGB", (300, 200), os.urandom(180000)).save(buf, "PNG")
            buf.seek(0)
            self.assertEqual(save(picture=(buf, "photo.png")).status_code, 303)
            response = self.client.get("/profile/photo")
            self.assertEqual(response.mimetype, "image/jpeg")
            self.assertEqual(Image.open(BytesIO(response.data)).size, (320, 320))
            self.client = app.test_client()
            self.assertEqual(signin().status_code, 200)
            self.assertIn("/profile/photo?v=", self.client.get("/shop").text)
            self.assertEqual(save(remove_photo="on").status_code, 303)
            self.assertIn(claims["picture"], self.client.get("/profile").text)
            self.assertEqual(self.client.get("/profile/photo").status_code, 404)
            self.assertEqual(self.client.get("/shop").status_code, 200)
            verify.return_value = dict(claims, sub="different")
            self.assertEqual(signin().status_code, 409)

    def test_account_activity(self):
        seller = self.client
        auth = self.account("owner")
        def layout(html):
            # Signed CSRF values can change between requests even in the same session.
            return re.sub(r'(?<=name="csrf_token" value=")[^"]+', 'TOKEN', html)
        shop = layout(seller.get("/shop").text)
        for page in ["profile", "eco", "sell-history", "cart", "deals", "favourites"]:
            response = seller.get("/"+page)
            self.assertEqual(response.status_code, 200)
            for tag in ("header", "nav", "footer"):
                pattern = rf"<{tag} .*?</{tag}>"
                self.assertEqual(re.findall(pattern, layout(response.text), re.S),
                                 re.findall(pattern, shop, re.S))
        self.assertIn("No listings yet", seller.get("/eco").text)
        item = seller.post("/api/products", headers=auth, json=dict(model="My tablet", brand="Test",
            category="tablet", description="Device", price=23, condition="good")).json["product_id"]
        self.assertIn("Currently listed<strong>1", seller.get("/profile").text)
        self.client = app.test_client()
        buyer = self.account("other")
        sold = "/listings/"+item+"/sold"
        self.assertEqual(self.client.post(sold, headers=buyer).status_code, 404)
        for kind in ("cart", "favourites"):
            path = "/api/saved/"+kind+"/"+item
            self.assertEqual(self.client.post(path, headers=buyer).status_code, 200)
            self.assertIn(item, self.client.get("/"+kind).text)
            self.assertNotIn(item, seller.get("/"+kind).text)
        for _ in range(2):
            self.assertEqual(seller.post(sold, headers=auth).status_code, 303)
        self.assertIn("Products sold<strong>1", seller.get("/profile").text)
        eco = seller.get("/eco").text
        self.assertIn("1 item sold", eco)
        self.assertIn('stroke-dasharray="1 100"', eco)
        self.assertIn("Currently listed<strong>0", seller.get("/profile").text)
        self.assertNotIn(item, self.client.get("/cart").text)
        self.assertNotIn(item, self.client.get("/api/shop/products").text)
        self.assertEqual(seller.delete("/api/products/"+item, headers=auth).status_code, 404)

    def test_session_lifecycle(self):
        auth = self.account("secure")
        cookie = self.client.get_cookie("session")
        self.assertTrue(cookie.http_only)
        self.assertEqual(cookie.same_site, "Lax")
        self.assertEqual(self.client.post("/logout").status_code, 400)
        self.assertEqual(self.client.post("/logout", headers=auth).status_code, 302)
        self.client.set_cookie("session", cookie.value)
        self.assertEqual(self.client.get("/api/products").status_code, 401)
        self.assertEqual(self.client.get("/profile").status_code, 302)

    def test_security_defaults(self):
        response = self.client.get("/login")
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/", base_url="http://invalid.example").status_code, 400)
        self.assertEqual(self.client.post("/signup", data=b"x"*70000,
                         content_type="application/x-www-form-urlencoded").status_code, 413)
        for path in ("/api/chat/history", "/api/shop/products", "/api/products"):
            self.assertEqual(self.client.get(path).status_code, 401)

    def test_shared_request_limit(self):
        from unittest.mock import patch
        from app import throttle
        from werkzeug.exceptions import TooManyRequests
        from uuid import uuid4
        identity = uuid4().hex
        with app.app_context(), patch("app.time.time", return_value=1800000000) as clock:
            throttle("test", identity, 2)
            throttle("test", identity, 2)
            with self.assertRaises(TooManyRequests):
                throttle("test", identity, 2)
            with self.assertRaises(TooManyRequests):
                throttle("test", identity, 2)
            clock.return_value += 60
            throttle("test", identity, 2)

    def test_email_required(self):
        from unittest.mock import patch
        from uuid import uuid4
        name = "verified" + uuid4().hex[:8]
        form = dict(username=name, email=name+"@example.org", terms="on",
                    password="test password 123", confirm_password="test password 123",
                    csrf_token=self.token())
        self.verified = False
        self.assertEqual(self.client.post("/signup", data=form).location, "/verify-email")
        self.firebase.assert_called_with("sendOobCode", "test", requestType="VERIFY_EMAIL", idToken=form["email"])
        self.assertEqual(self.client.get("/profile").location, "/login")
        self.assertEqual(self.client.post("/login", data=form).location, "/verify-email")
        self.assertEqual(self.client.get("/api/products").status_code, 401)
        self.verified = True
        self.assertEqual(self.client.post("/login", data=form).location, "/shop")
        self.assertEqual(self.client.get("/profile").status_code, 200)

    def test_verification_delivery_failure(self):
        from uuid import uuid4
        name = "delivery"+uuid4().hex[:8]
        form = dict(username=name, email=name+"@example.org", terms="on",
                    password="test password 123", confirm_password="test password 123",
                    csrf_token=self.token())
        self.firebase.side_effect = [{"localId":name, "idToken":"test"}, None]
        self.assertEqual(self.client.post("/signup",data=form).status_code,503)
        self.assertEqual(self.client.get("/api/products").status_code,401)

    def test_local_migration(self):
        from werkzeug.security import generate_password_hash
        from uuid import uuid4
        name = "legacy"+uuid4().hex[:8]
        with app.app_context():
            db.session.add(Account(username=name, email=name+"@example.org",
                                   password_hash=generate_password_hash("existing password")))
            db.session.commit()
        form = dict(username=name, password="incorrect", csrf_token=self.token())
        self.assertEqual(self.client.post("/login",data=form).status_code,401)
        self.firebase.assert_not_called()
        form["password"] = "existing password"
        self.assertEqual(self.client.post("/login",data=form).location,"/verify-email")
        self.assertEqual(self.client.get("/api/products").status_code,401)

    def test_firebase_disabled(self):
        from unittest.mock import patch
        import time
        from uuid import uuid4
        uid=uuid4().hex
        claims=dict(auth_time=int(time.time())-2, sub=uid, email=uid+"@example.org", email_verified=True,
                    firebase={"sign_in_provider":"google.com"})
        with patch.dict(app.config, CHECK_FIREBASE=True), patch.dict(app.config["FIREBASE_WEB"], projectId="testing"), \
                patch("app.verify_firebase_token", return_value=claims), patch("app.firebase_active") as active:
            active.return_value=True
            self.assertEqual(self.client.post("/auth/google", headers={"X-CSRFToken":self.token()},
                                              json={"idToken":"test"}).status_code,200)
            active.return_value=False
            self.assertEqual(self.client.get("/profile").status_code,401)
            self.assertEqual(self.client.get("/api/products").status_code,401)

    def test_script_policy(self):
        for path in ["/", "/login", "/signup", "/missing"]:
            response=self.client.get(path)
            policy=response.headers["Content-Security-Policy"]
            self.assertIn("script-src-attr 'none'",policy)
            self.assertNotIn("unsafe-eval",policy)
            self.assertNotRegex(response.text, r'\son(?:click|submit|input|keydown)=')
            for nonce in re.findall(r'<script nonce="([^"]+)"',response.text):
                self.assertIn("nonce-"+nonce,policy)

    def test_production_transport(self):
        from flask import Flask
        from security import configure
        from unittest.mock import patch
        server=Flask("transport-test")
        server.config["TRUSTED_HOSTS"]=["shop.example.org"]
        with self.assertRaises(RuntimeError):
            configure(server,True,"postgresql://db/app")
        server.config["FIREBASE_WEB"] = {"projectId":"test"}
        with patch.dict(os.environ,
                        MFA_KEY="test",TRUSTED_PROXY_CIDRS="192.0.2.0/24"):
            configure(server,True,"postgresql://db/app?sslmode=verify-full&sslrootcert=/ca.pem")
        server.add_url_rule("/", "test", lambda:"ok")
        client=server.test_client()
        url="http://shop.example.org/"
        self.assertEqual(client.get(url,headers={"X-Forwarded-Proto":"https"}).status_code,400)
        self.assertEqual(client.get(url,headers={"X-Forwarded-Proto":"https"},
                         environ_overrides={"REMOTE_ADDR":"192.0.2.1"}).status_code,200)

    def test_profile_menu(self):
        self.account("menu")
        html = self.client.get("/shop").text.split("<!-- Menu Items -->")[1].split("</form>")[0]
        self.assertEqual(re.findall(r"<span[^>]*>([^<]+)</span>", html),
                         ["Edit Profile", "Settings", "Orders", "Logout"])
        for path in ("/edit-profile", "/settings", "/orders"):
            self.assertEqual(self.client.get(path).status_code, 200)
        from uuid import uuid4
        name = "renamed"+uuid4().hex[:8]
        result = self.client.post("/edit-profile", data=dict(username=name, csrf_token=self.token("/edit-profile")))
        self.assertEqual(result.status_code, 303)
        self.assertIn(name, self.client.get("/shop").text)
        self.assertEqual(self.client.post("/settings", data=dict(csrf_token=self.token("/settings"))).status_code, 303)
        self.assertEqual(self.client.get("/shop").status_code, 200)

    def test_private_profile_details(self):
        from uuid import uuid4
        owner = self.client
        headers = self.account("contact")
        name = "private" + uuid4().hex[:8]
        details = dict(phone="+91 98765 43210", address="123 Sample Street", address2="Unit 7",
                       city="Jammu", state="Jammu and Kashmir", postal_code="001234", country="India")
        def save(**changes):
            return owner.post("/edit-profile", data=dict(username=name, **changes), headers=headers)
        self.assertEqual(save(**details).status_code, 303)
        self.assertEqual(save(phone="invalid").status_code, 400)
        self.assertEqual(save(address="a"*161).status_code, 400)
        page = owner.get("/edit-profile").text
        for value in details.values():
            self.assertIn(value, page)
        self.assertNotIn(details["phone"], owner.get("/shop").text)
        self.client = app.test_client()
        self.account("other")
        other = self.client.get("/edit-profile").text
        self.assertNotIn(details["phone"], other)
        self.assertNotIn(details["address"], other)
        self.assertEqual(save(**dict.fromkeys(details, "")).status_code, 303)
        self.assertNotIn(details["phone"], owner.get("/edit-profile").text)
