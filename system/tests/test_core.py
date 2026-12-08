import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from conftest import DATA_JS, first_sku


def test_auth_required_and_login(env):
    anon = TestClient(env.app)
    assert anon.get("/api/customers").status_code == 401
    assert anon.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"}).status_code == 401
    s = anon.post("/api/auth/login", json={"username": "admin", "password": "correct-horse-1"}).json()
    assert s["token"].startswith("tms_")
    h = {"Authorization": "Bearer " + s["token"]}
    assert anon.get("/api/me", headers=h).json()["user"]["username"] == "admin"
    anon.post("/api/auth/logout", headers=h)
    assert anon.get("/api/me", headers=h).status_code == 401


def test_products_imported(env):
    from tmt.services.catalog import parse_data_js
    want = parse_data_js(DATA_JS.read_text(encoding="utf-8"))["products"]
    ps = env.c.get("/api/products", params={"limit": 1000}).json()
    assert len(ps) == len(want) >= 100
    assert all(p["price"] > 0 and p["image"].startswith("https://tmt-craft.com/") for p in ps)


def test_public_order_recomputes_prices(env):
    p = first_sku(env)
    pub = TestClient(env.app)
    r = pub.post("/api/public/orders", json={
        "customer": {"name": "Lan", "phone": "+84 912 345 678", "address": "1 Lê Lợi, Q1"},
        "items": [{"sku": p["sku"], "qty": 2, "color": 0, "text": "LAN", "price": 1}], "payment": "cod"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["subtotal"] == 2 * p["price"]
    shop = env.c.get("/api/stats").json()  # noqa: just exercising
    assert d["total"] == d["subtotal"] + d["shipping_fee"]
    o = env.c.get(f"/api/orders/{d['code']}").json()
    assert o["source"] == "web" and o["ship_phone"] == "0912345678"
    assert o["items"][0]["personalization"] == "LAN" and o["items"][0]["color"]
    c = env.c.get("/api/customers", params={"q": "0912345678"}).json()
    assert len(c) == 1 and c[0]["orders_count"] == 1 and c[0]["stage"] == "customer"
    # same phone again → same customer
    pub.post("/api/public/orders", json={"customer": {"name": "Lan", "phone": "0912345678", "address": "x"},
                                         "items": [{"sku": p["sku"], "qty": 1}]})
    assert env.c.get("/api/customers", params={"q": "Lan"}).json()[0]["orders_count"] == 2


def test_public_order_validation(env):
    pub = TestClient(env.app)
    assert pub.post("/api/public/orders", json={"customer": {"name": "A", "phone": "123", "address": "x"},
                                                "items": [{"sku": first_sku(env)["sku"]}]}).status_code == 400
    assert pub.post("/api/public/orders", json={"customer": {"name": "A", "phone": "0912345678", "address": "x"},
                                                "items": [{"sku": "nope"}]}).status_code == 400
    assert pub.post("/api/public/orders", json={"customer": {"name": "A", "phone": "0912345678", "address": "x"},
                                                "items": []}).status_code == 400


def test_free_shipping_threshold(env):
    ps = env.c.get("/api/products", params={"limit": 1000}).json()
    big = max(ps, key=lambda p: p["price"])
    d = TestClient(env.app).post("/api/public/orders", json={
        "customer": {"name": "B", "phone": "0987654321", "address": "x"},
        "items": [{"sku": big["sku"], "qty": 10}]}).json()
    assert d["shipping_fee"] == 0


def test_order_status_flow(env):
    p = first_sku(env)
    o = env.c.post("/api/orders", json={"customer": {"name": "C", "phone": "0901234567", "address": "y"},
                                        "items": [{"sku": p["sku"], "qty": 1}], "payment_method": "cod"}).json()
    assert env.c.post(f"/api/orders/{o['code']}/status", json={"status": "delivered"}).status_code == 409
    for s in ("confirmed", "printing", "shipping", "delivered"):
        r = env.c.post(f"/api/orders/{o['code']}/status", json={"status": s})
        assert r.status_code == 200, r.text
    o2 = r.json()
    assert o2["payment_status"] == "paid" and len(o2["events"]) == 5
    assert env.c.post(f"/api/orders/{o['code']}/status", json={"status": "new", "force": True}).json()["status"] == "new"


def test_customer_crud_merge_notes_tasks(env):
    a = env.c.post("/api/customers", json={"name": "Đỗ Minh", "phone": "0911111111", "tags": "vip-tiem,hn"}).json()
    assert env.c.post("/api/customers", json={"name": "X", "phone": "0911111111"}).status_code == 409
    b = env.c.post("/api/customers", json={"name": "Minh FB", "email": "m@example.com"}).json()
    assert env.c.get("/api/customers", params={"q": "do minh"}).json()[0]["id"] == a["id"]
    env.c.post(f"/api/customers/{b['id']}/notes", json={"text": "hỏi giá móc khóa"})
    m = env.c.post("/api/customers/merge", json={"keep": a["id"], "drop": b["id"]}).json()
    assert m["email"] == "m@example.com"
    assert env.c.get(f"/api/customers/{b['id']}").status_code == 404
    t = env.c.post("/api/tasks", json={"title": "Gọi lại", "customer_id": a["id"], "due_at": "2026-12-10T09:00"}).json()
    assert t["due_at"] == "2026-12-10T02:00:00Z"
    assert env.c.get("/api/tasks").json()[0]["customer_name"] == "Đỗ Minh"
    env.c.patch(f"/api/tasks/{t['id']}", json={"done": True})
    assert env.c.get("/api/tasks").json() == []


def _meta_setup(env):
    env.c.put("/api/channels/meta", json={"app_secret": "s3cret", "verify_token": "vt", "page_id": "111",
                                          "page_access_token": "PAT", "ig_user_id": "999"})


def test_meta_webhook_inbox_and_reply(env, net):
    _meta_setup(env)
    pub = TestClient(env.app)
    assert pub.get("/webhooks/meta", params={"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "42"}).text == "42"
    assert pub.get("/webhooks/meta", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"}).status_code == 403
    payload = {"object": "page", "entry": [{"messaging": [{"sender": {"id": "PSID1"}, "timestamp": 1765180800000,
                                                           "message": {"mid": "m1", "text": "Shop ơi móc khóa còn không?"}}]}]}
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"s3cret", raw, hashlib.sha256).hexdigest()
    net.on("GET", "/PSID1", body={"name": "Hà Phạm"})
    assert pub.post("/webhooks/meta", content=raw, headers={"x-hub-signature-256": "sha256=bad"}).status_code == 403
    assert pub.post("/webhooks/meta", content=raw, headers={"x-hub-signature-256": sig}).status_code == 200
    assert pub.post("/webhooks/meta", content=raw, headers={"x-hub-signature-256": sig}).status_code == 200  # retry → dedupe
    convs = env.c.get("/api/conversations").json()
    assert len(convs) == 1 and convs[0]["unread"] == 1 and convs[0]["customer_name"] == "Hà Phạm"
    v = env.c.get(f"/api/conversations/{convs[0]['id']}").json()
    assert len(v["messages"]) == 1
    net.on("POST", "/me/messages", body={"message_id": "out1"})
    m = env.c.post(f"/api/conversations/{v['id']}/reply", json={"text": "Còn ạ!"}).json()
    assert m["status"] == "sent"
    sent = json.loads(net.calls[-1].content)
    assert sent["recipient"]["id"] == "PSID1" and sent["message"]["text"] == "Còn ạ!"
    net.on("POST", "/me/messages", status=400, body={"error": {"message": "outside 24h window"}})
    m = env.c.post(f"/api/conversations/{v['id']}/reply", json={"text": "?"}).json()
    assert m["status"] == "failed" and "24h" in m["error"]


def test_zalo_webhook_and_reply(env, net):
    env.c.put("/api/channels/zalo", json={"app_id": "a", "app_secret": "b", "access_token": "ZT"})
    body = {"app_id": "a", "event_name": "user_send_text", "timestamp": "1765180800000",
            "sender": {"id": "ZU1"}, "message": {"msg_id": "z1", "text": "Xin giá"}}
    assert TestClient(env.app).post("/webhooks/zalo", json=body).status_code == 200
    cv = env.c.get("/api/conversations", params={"channel": "zalo"}).json()[0]
    net.on("POST", "/oa/message/cs", body={"error": 0, "data": {"message_id": "zm"}})
    assert env.c.post(f"/api/conversations/{cv['id']}/reply", json={"text": "Dạ 89k"}).json()["status"] == "sent"
    assert net.calls[-1].headers["access_token"] == "ZT"


def test_channel_secrets_masked(env):
    _meta_setup(env)
    meta = next(c for c in env.c.get("/api/channels").json() if c["name"] == "meta")
    assert meta["configured"] and meta["config"]["page_access_token"].startswith("••••")
    assert "s3cret" not in json.dumps(meta)


def test_post_publish_multi_channel(env, net):
    _meta_setup(env)
    env.c.put("/api/channels/pinterest", json={"access_token": "PT", "board_id": "B1"})
    net.on("POST", "/111/photos", body={"id": "ph1", "post_id": "111_222"})
    net.on("POST", "/999/media", body={"id": "cont"})
    net.on("POST", "/999/media_publish", body={"id": "igm"})
    net.on("GET", "/igm", body={"permalink": "https://instagram.com/p/x"})
    net.on("POST", "/v5/pins", status=403, body={"message": "trial"})
    sku = first_sku(env)["sku"]
    p = env.c.post("/api/posts", json={"channels": ["facebook", "instagram", "pinterest"], "product_sku": sku,
                                       "publish_now": True}).json()
    assert p["status"] == "partial", p
    assert p["results"]["facebook"]["ok"] and p["results"]["instagram"]["url"] == "https://instagram.com/p/x"
    assert not p["results"]["pinterest"]["ok"]
    net.on("POST", "/v5/pins", body={"id": "pin9"})
    n_fb = sum("/photos" in str(c.url) for c in net.calls)
    p = env.c.post(f"/api/posts/{p['id']}/publish").json()
    assert p["status"] == "published"
    assert sum("/photos" in str(c.url) for c in net.calls) == n_fb  # retry didn't repost to Facebook


def test_scheduled_post_job(env, net):
    from tmt import jobs
    _meta_setup(env)
    net.on("POST", "/111/feed", body={"id": "111_1"})
    p = env.c.post("/api/posts", json={"channels": "facebook", "body": "Sale 12/12", "scheduled_at": "2020-01-01T00:00"}).json()
    assert p["status"] == "scheduled"
    out = jobs.publish_due(env.con)
    assert [x["status"] for x in out] == ["published"]
    assert jobs.publish_due(env.con) == []


def test_shopee_sync_idempotent(env, net):
    from tmt import jobs
    env.c.put("/api/channels/shopee", json={"partner_id": "1", "partner_key": "k", "shop_id": "2", "access_token": "t"})
    sku = first_sku(env)["sku"]
    net.on("GET", "get_order_list", body={"response": {"order_list": [{"order_sn": "SN1"}], "more": False}})
    detail = {"order_sn": "SN1", "order_status": "READY_TO_SHIP", "total_amount": 150000, "create_time": 1765180800,
              "buyer_user_id": 77, "buyer_username": "bun", "estimated_shipping_fee": 20000,
              "recipient_address": {"name": "Bùn", "phone": "84933333333", "full_address": "HCM"},
              "item_list": [{"model_sku": sku, "item_name": "Móc", "model_quantity_purchased": 2, "model_discounted_price": 65000}]}
    net.on("GET", "get_order_detail", body={"response": {"order_list": [detail]}})
    assert jobs.sync_marketplaces(env.con)["shopee"]["created"] == 1
    detail["order_status"] = "SHIPPED"
    r = jobs.sync_marketplaces(env.con)["shopee"]
    assert r["created"] == 0
    os_ = env.c.get("/api/orders", params={"source": "shopee"}).json()
    assert len(os_) == 1 and os_[0]["status"] == "shipping" and os_[0]["total"] == 150000
    assert os_[0]["ship_phone"] == "0933333333"
    q = net.calls[0].url.params
    assert q["sign"] and q["partner_id"] == "1"


def test_contact_form_creates_web_conversation(env):
    r = TestClient(env.app).post("/api/public/contact", json={"name": "Vy", "phone": "0977777777", "message": "Làm logo được không?"})
    assert r.status_code == 200
    cv = env.c.get("/api/conversations", params={"channel": "web"}).json()
    assert cv[0]["customer_name"] == "Vy"
    m = env.c.post(f"/api/conversations/{cv[0]['id']}/reply", json={"text": "ok"}).json()
    assert m["status"] == "failed"  # web has no chat channel; stored as note


def test_rate_limit(env):
    pub = TestClient(env.app)
    codes = [pub.post("/api/public/contact", json={"phone": "0977777777", "message": "x"}).status_code for _ in range(7)]
    assert codes[:5] == [200] * 5 and codes[-1] == 429


def test_stats(env):
    p = first_sku(env)
    env.c.post("/api/orders", json={"customer": {"name": "S", "phone": "0955555555"}, "items": [{"sku": p["sku"], "qty": 3}]})
    s = env.c.get("/api/stats").json()
    assert s["orders"] == 1 and s["top_products"][0]["qty"] == 3 and s["to_process"] == 1


def test_admin_ui_served(env):
    r = TestClient(env.app).get("/admin/")
    assert r.status_code == 200 and "TMT Craft" in r.text
