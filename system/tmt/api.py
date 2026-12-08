"""HTTP API: admin (bearer token), public website endpoints, channel webhooks, admin UI."""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import channels, jobs
from .channels import ChannelError
from .config import Config
from .db import connect, migrate
from .services import auth, catalog, crm, inbox, orders, posts, settings, stats
from .util import Err, clip, jdump, now

log = logging.getLogger("tmt.api")
ADMIN_DIR = Path(__file__).parent / "admin"
OWNERS = ("web", "meta", "zalo", "pinterest", "tiktok", "shopee")


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config()
    con0 = connect(cfg.db_path)
    migrate(con0)
    con0.close()

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = asyncio.create_task(jobs.loop(cfg.db_path)) if cfg.jobs else None
        yield
        if task:
            task.cancel()

    app = FastAPI(title="TMT Craft CRM", version="0.1.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.cfg = cfg
    app.add_middleware(CORSMiddleware, allow_origins=cfg.public_origins, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])

    @app.exception_handler(Err)
    async def _err(_, e: Err):
        return JSONResponse({"error": e.msg}, status_code=e.status)

    @app.exception_handler(ChannelError)
    async def _cerr(_, e: ChannelError):
        return JSONResponse({"error": str(e)}, status_code=502)

    # ---------- deps ----------
    def db():
        con = connect(cfg.db_path)
        try:
            yield con
        finally:
            con.close()

    def user(request: Request, con=Depends(db)) -> dict:
        h = request.headers.get("authorization", "")
        if not h.lower().startswith("bearer "):
            raise Err(401, "Thiếu token (Authorization: Bearer …)")
        return auth.verify(con, h[7:].strip())

    def actor(u: dict) -> str:
        return u["user"]["username"]

    async def body(request: Request) -> dict:
        try:
            b = await request.json()
        except Exception:
            raise Err(400, "Body phải là JSON")
        if not isinstance(b, dict):
            raise Err(400, "Body phải là JSON object")
        return b

    def client_ip(request: Request) -> str:
        if cfg.trust_proxy and request.headers.get("x-real-ip"):
            return request.headers["x-real-ip"]
        return request.client.host if request.client else "?"

    hits: dict[str, deque] = defaultdict(deque)

    def limit(request: Request, bucket: str, n: int, per: int):
        k, t = f"{bucket}:{client_ip(request)}", time.monotonic()
        q = hits[k]
        while q and q[0] < t - per:
            q.popleft()
        if len(q) >= n:
            raise Err(429, "Bạn thao tác quá nhanh, vui lòng thử lại sau ít phút.")
        q.append(t)


    # ---------- auth ----------
    @app.post("/api/auth/login")
    async def login(request: Request, con=Depends(db)):
        limit(request, "login", 10, 300)
        b = await body(request)
        return auth.login(con, b.get("username", ""), b.get("password", ""), cfg.session_hours)

    @app.post("/api/auth/logout")
    def logout(u=Depends(user), con=Depends(db)):
        auth.revoke(con, u["token_id"])
        return {"ok": True}

    @app.get("/api/me")
    def me(u=Depends(user)):
        return {"user": u["user"], "kind": u["kind"]}

    @app.get("/api/tokens")
    def tokens(u=Depends(user), con=Depends(db)):
        return auth.list_tokens(con)

    @app.post("/api/tokens")
    async def new_token(request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return auth.issue(con, u["user"]["id"], clip(b.get("name") or "api", 60), "api")

    @app.delete("/api/tokens/{tid}")
    def del_token(tid: int, u=Depends(user), con=Depends(db)):
        auth.revoke(con, tid)
        return {"ok": True}

    # ---------- dashboard ----------
    @app.get("/api/stats")
    def get_stats(days: int = 30, u=Depends(user), con=Depends(db)):
        return stats.dashboard(con, max(1, min(days, 365)))

    # ---------- customers ----------
    @app.get("/api/customers")
    def customers(q: str | None = None, stage: str | None = None, tag: str | None = None, limit: int = 50, offset: int = 0,
                  u=Depends(user), con=Depends(db)):
        return crm.list_customers(con, q, stage, tag, limit, offset)

    @app.post("/api/customers")
    async def customer_create(request: Request, u=Depends(user), con=Depends(db)):
        return crm.create(con, await body(request))

    @app.post("/api/customers/merge")
    async def customer_merge(request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return crm.merge(con, int(b["keep"]), int(b["drop"]))

    @app.get("/api/customers/{cid}")
    def customer(cid: int, u=Depends(user), con=Depends(db)):
        return crm.get_customer(con, cid)

    @app.patch("/api/customers/{cid}")
    async def customer_update(cid: int, request: Request, u=Depends(user), con=Depends(db)):
        return crm.update(con, cid, await body(request))

    @app.post("/api/customers/{cid}/notes")
    async def customer_note(cid: int, request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return crm.add_activity(con, cid, b.get("text", ""), b.get("kind") or "note", actor(u))

    # ---------- tasks ----------
    @app.get("/api/tasks")
    def tasks(include_done: bool = False, due_before: str | None = None, u=Depends(user), con=Depends(db)):
        return crm.list_tasks(con, include_done, due_before)

    @app.post("/api/tasks")
    async def task_create(request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return crm.add_task(con, b.get("title", ""), b.get("customer_id"), b.get("order_id"), b.get("due_at"))

    @app.patch("/api/tasks/{tid}")
    async def task_update(tid: int, request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return crm.complete_task(con, tid, bool(b.get("done", True)))

    # ---------- orders ----------
    @app.get("/api/orders")
    def order_list(status: str | None = None, source: str | None = None, customer_id: int | None = None, q: str | None = None,
                   since: str | None = None, until: str | None = None, limit: int = 50, offset: int = 0,
                   u=Depends(user), con=Depends(db)):
        return orders.list_orders(con, status, source, customer_id, q, since, until, limit, offset)

    @app.post("/api/orders")
    async def order_create(request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return orders.create(con, b, source=b.get("source") or "manual", trust_prices=True, actor=actor(u))

    @app.get("/api/orders/{ref}")
    def order(ref: str, u=Depends(user), con=Depends(db)):
        return orders.get(con, ref)

    @app.patch("/api/orders/{ref}")
    async def order_update(ref: str, request: Request, u=Depends(user), con=Depends(db)):
        return orders.update(con, ref, await body(request), actor(u))

    @app.post("/api/orders/{ref}/status")
    async def order_status(ref: str, request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return orders.set_status(con, ref, b.get("status", ""), b.get("note"), actor(u), bool(b.get("force")))

    # ---------- inbox ----------
    @app.get("/api/conversations")
    def convs(channel: str | None = None, status: str = "open", unread: bool | None = None, customer_id: int | None = None,
              q: str | None = None, limit: int = 50, offset: int = 0, u=Depends(user), con=Depends(db)):
        return inbox.list_conversations(con, channel, status, unread, customer_id, q, limit, offset)

    @app.get("/api/conversations/{cv}")
    def conv(cv: int, limit: int = 100, u=Depends(user), con=Depends(db)):
        return inbox.get_conversation(con, cv, limit)

    @app.post("/api/conversations/{cv}/reply")
    async def conv_reply(cv: int, request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        return await asyncio.to_thread(_with_con, cfg.db_path, jobs.send_reply, cv, b.get("text", ""), actor(u))

    @app.post("/api/conversations/{cv}/status")
    async def conv_status(cv: int, request: Request, u=Depends(user), con=Depends(db)):
        return inbox.set_status(con, cv, (await body(request)).get("status", ""))

    # ---------- products ----------
    @app.get("/api/products")
    def products(q: str | None = None, category: str | None = None, active: bool | None = True, limit: int = 200,
                 offset: int = 0, u=Depends(user), con=Depends(db)):
        return catalog.list_products(con, q, category, active, limit, offset)

    @app.post("/api/products/import")
    async def products_import(request: Request, u=Depends(user), con=Depends(db)):
        """Body: {"catalog": {...}} (window.CATALOG) or {"data_js": "<text of js/data.js>"} or {"products": [...]}."""
        b = await body(request)
        if "data_js" in b:
            return catalog.import_catalog(con, catalog.parse_data_js(b["data_js"]), cfg.site_url)
        if "catalog" in b:
            return catalog.import_catalog(con, b["catalog"], cfg.site_url)
        return catalog.upsert_products(con, b.get("products") or [])

    @app.get("/api/products/{sku}")
    def product(sku: str, u=Depends(user), con=Depends(db)):
        return catalog.get_product(con, sku)

    @app.patch("/api/products/{sku}")
    async def product_update(sku: str, request: Request, u=Depends(user), con=Depends(db)):
        return catalog.update_product(con, sku, await body(request))

    # ---------- posts ----------
    @app.get("/api/posts")
    def post_list(status: str | None = None, limit: int = 50, offset: int = 0, u=Depends(user), con=Depends(db)):
        return posts.list_posts(con, status, limit, offset)

    @app.post("/api/posts")
    async def post_create(request: Request, u=Depends(user), con=Depends(db)):
        b = await body(request)
        p = posts.create(con, {**b, "publish": False} if b.get("publish_now") else b, cfg.site_url)
        if b.get("publish_now"):
            return await asyncio.to_thread(_with_con, cfg.db_path, jobs.publish_now, p["id"])
        return p

    @app.get("/api/posts/{pid}")
    def post(pid: int, u=Depends(user), con=Depends(db)):
        return posts.get(con, pid)

    @app.patch("/api/posts/{pid}")
    async def post_update(pid: int, request: Request, u=Depends(user), con=Depends(db)):
        return posts.update(con, pid, await body(request))

    @app.delete("/api/posts/{pid}")
    def post_delete(pid: int, u=Depends(user), con=Depends(db)):
        posts.delete(con, pid)
        return {"ok": True}

    @app.post("/api/posts/{pid}/publish")
    async def post_publish(pid: int, u=Depends(user)):
        return await asyncio.to_thread(_with_con, cfg.db_path, jobs.publish_now, pid)

    # ---------- channels ----------
    @app.get("/api/channels")
    def channel_list(u=Depends(user), con=Depends(db)):
        return channels.status(con)

    @app.put("/api/channels/{name}")
    async def channel_set(name: str, request: Request, u=Depends(user), con=Depends(db)):
        if name not in OWNERS or name == "web":
            raise Err(404, f"Kênh cấu hình được: {', '.join(OWNERS[1:])}")
        b = await body(request)
        channels.save_cfg(con, name, b, channels.get(con, name).KEYS)
        return next(c for c in channels.status(con) if c["name"] == name)

    @app.post("/api/channels/{name}/test")
    async def channel_test(name: str, u=Depends(user)):
        def run(con):
            return channels.get(con, name).check()
        return await asyncio.to_thread(_with_con, cfg.db_path, run)

    @app.post("/api/sync")
    async def sync(channel: str | None = None, u=Depends(user)):
        return await asyncio.to_thread(_with_con, cfg.db_path, jobs.sync_marketplaces, channel)

    @app.get("/api/webhook-log")
    def webhook_log(limit: int = 50, u=Depends(user), con=Depends(db)):
        from .db import all_
        return all_(con, "SELECT id,channel,ok,note,substr(payload,1,500) payload,at FROM webhook_log ORDER BY id DESC LIMIT ?",
                    (min(limit, 500),))

    # ---------- public (website) ----------
    @app.get("/api/public/health")
    def health():
        return {"ok": True, "time": now()}

    @app.post("/api/public/orders")
    async def public_order(request: Request, con=Depends(db)):
        limit(request, "order", 8, 600)
        b = await body(request)
        if b.get("website"):  # honeypot field
            raise Err(400, "Không hợp lệ")
        c = b.get("customer") or {}
        if not (c.get("name") or "").strip() or not c.get("phone") or not (c.get("address") or "").strip():
            raise Err(400, "Vui lòng nhập họ tên, số điện thoại và địa chỉ")
        colors = settings.shop(con).get("colors") or []
        items = []
        for it in (b.get("items") or [])[:40]:
            col = it.get("color")
            if isinstance(col, int):
                col = colors[col] if 0 <= col < len(colors) else None
            items.append({"sku": str(it.get("sku") or ""), "qty": it.get("qty"), "color": col, "text": it.get("text")})
        pm = b.get("payment") if b.get("payment") in ("cod", "bank") else "cod"
        o = orders.create(con, {"customer": {k: c.get(k) for k in ("name", "phone", "address", "email")}, "items": items,
                                "payment_method": pm, "note": b.get("note"), "lang": clip(b.get("lang"), 5) or None},
                          source="web", trust_prices=False, actor="website")
        return {"code": o["code"], "subtotal": o["subtotal"], "shipping_fee": o["shipping_fee"], "total": o["total"],
                "payment_method": o["payment_method"]}

    @app.post("/api/public/contact")
    async def public_contact(request: Request, con=Depends(db)):
        limit(request, "contact", 5, 600)
        b = await body(request)
        if b.get("website"):
            raise Err(400, "Không hợp lệ")
        text = (b.get("message") or "").strip()
        if not text or not (b.get("phone") or b.get("email")):
            raise Err(400, "Vui lòng nhập nội dung và số điện thoại hoặc email")
        key = (b.get("phone") or b.get("email")).strip()
        inbox.receive(con, channel="web", thread_id=f"web:{key}", sender_id=f"web:{key}", text=text,
                      sender_name=clip(b.get("name"), 120) or None, phone=b.get("phone"), email=b.get("email"))
        return {"ok": True}

    # ---------- webhooks ----------
    def wlog(con, channel, ok, note, payload: bytes):
        con.execute("INSERT INTO webhook_log(channel,ok,note,payload,at) VALUES(?,?,?,?,?)",
                    (channel, int(ok), clip(note, 300), payload[:4000].decode("utf-8", "replace"), now()))
        con.execute("DELETE FROM webhook_log WHERE id <= (SELECT MAX(id) FROM webhook_log) - 500")

    def ingest(con, items: list[dict], enrich=None):
        n = 0
        for m in items:
            name = enrich(m["sender_id"]) if enrich and not crm.find(con, identity=(m["channel"], m["sender_id"])) else None
            if inbox.receive(con, sender_name=name, **m):
                n += 1
        return n

    @app.get("/webhooks/meta")
    def meta_verify(request: Request, con=Depends(db)):
        p = request.query_params
        ch = channels.get(con, "meta")
        if p.get("hub.mode") == "subscribe" and ch.cfg.get("verify_token") and p.get("hub.verify_token") == ch.cfg["verify_token"]:
            return PlainTextResponse(p.get("hub.challenge", ""))
        raise Err(403, "verify_token sai")

    @app.post("/webhooks/meta")
    async def meta_hook(request: Request, con=Depends(db)):
        raw = await request.body()
        ch = channels.get(con, "meta")
        if not ch.verify_signature(raw, request.headers.get("x-hub-signature-256")):
            wlog(con, "meta", False, "chữ ký sai", raw)
            raise Err(403, "Chữ ký không hợp lệ")
        items = ch.parse(json.loads(raw or b"{}"))
        n = await asyncio.to_thread(_with_con, cfg.db_path, ingest, items, ch.profile_name)
        wlog(con, "meta", True, f"{n} tin", raw)
        return {"ok": True}

    @app.post("/webhooks/zalo")
    async def zalo_hook(request: Request, con=Depends(db)):
        raw = await request.body()
        payload = json.loads(raw or b"{}")
        ch = channels.get(con, "zalo")
        if not ch.verify_signature(raw, payload, request.headers.get("x-zevent-signature")):
            wlog(con, "zalo", False, "chữ ký sai", raw)
            raise Err(403, "Chữ ký không hợp lệ")
        n = ingest(con, ch.parse(payload))
        wlog(con, "zalo", True, f"{payload.get('event_name')}: {n} tin", raw)
        return {"ok": True}

    @app.post("/webhooks/tiktok")
    async def tiktok_hook(request: Request, con=Depends(db)):
        raw = await request.body()
        ch = channels.get(con, "tiktok")
        ok = ch.verify_signature(raw, request.headers.get("authorization"))
        wlog(con, "tiktok", ok, "push" if ok else "chữ ký sai", raw)
        if not ok:
            raise Err(403, "Chữ ký không hợp lệ")
        asyncio.get_running_loop().run_in_executor(None, _with_con, cfg.db_path, jobs.sync_marketplaces, "tiktok")
        return {"ok": True}

    @app.post("/webhooks/shopee")
    async def shopee_hook(request: Request, con=Depends(db)):
        raw = await request.body()
        ch = channels.get(con, "shopee")
        url = f"{cfg.site_url}/webhooks/shopee"
        ok = ch.verify_signature(url, raw, request.headers.get("authorization"))
        wlog(con, "shopee", ok, "push" if ok else "chữ ký sai", raw)
        if not ok:
            raise Err(403, "Chữ ký không hợp lệ")
        asyncio.get_running_loop().run_in_executor(None, _with_con, cfg.db_path, jobs.sync_marketplaces, "shopee")
        return {"ok": True}

    # ---------- admin UI ----------
    @app.get("/admin")
    def admin_root():
        return RedirectResponse("/admin/")

    if ADMIN_DIR.exists():
        app.mount("/admin/", StaticFiles(directory=ADMIN_DIR, html=True), name="admin")

    return app


def _with_con(path: str, fn, *args):
    con = connect(path)
    try:
        return fn(con, *args)
    finally:
        con.close()
