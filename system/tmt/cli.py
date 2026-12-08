"""`tmt` — command line for the TMT Craft CRM. Talks to the API; run `tmt login` first."""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

from .client import ApiError, Client, load_conf, save_conf


def vnd(n) -> str:
    return f"{int(n or 0):,}₫".replace(",", ".")


def table(rows: list[dict], cols: list[tuple[str, str]]):
    if not rows:
        print("(trống)")
        return
    cells = [[str(r.get(k) if r.get(k) is not None else "") for k, _ in cols] for r in rows]
    w = [min(40, max(len(h), *(len(c[i]) for c in cells))) for i, (_, h) in enumerate(cols)]
    print("  ".join(h.ljust(w[i]) for i, (_, h) in enumerate(cols)))
    print("  ".join("-" * x for x in w))
    for c in cells:
        print("  ".join(v[:w[i]].ljust(w[i]) for i, v in enumerate(c)))


def kv(pairs: list[str]) -> dict:
    out = {}
    for p in pairs or []:
        if "=" not in p:
            sys.exit(f"Sai định dạng {p!r}, cần key=value")
        k, v = p.split("=", 1)
        out[k] = v
    return out


def parse_items(specs: list[str]) -> list[dict]:
    """sku[:qty[:color[:text]]] or name=...,price=...,qty=..."""
    items = []
    for s in specs:
        if "=" in s:
            d = dict(x.split("=", 1) for x in s.split(","))
            items.append({"name": d.get("name"), "sku": d.get("sku"), "qty": int(d.get("qty", 1)),
                          "unit_price": int(d["price"]) if "price" in d else None, "color": d.get("color"), "text": d.get("text")})
        else:
            p = s.split(":")
            items.append({"sku": p[0], "qty": int(p[1]) if len(p) > 1 and p[1] else 1,
                          "color": p[2] if len(p) > 2 else None, "text": p[3] if len(p) > 3 else None})
    return items


def build() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="tmt", description="TMT Craft CRM CLI")
    ap.add_argument("--json", action="store_true", help="in JSON thô (cho script/AI)")
    ap.add_argument("--url", help="URL server (mặc định từ cấu hình)")
    sp = ap.add_subparsers(dest="cmd", required=True)

    p = sp.add_parser("login", help="đăng nhập và lưu API token")
    p.add_argument("--url"); p.add_argument("--username"); p.add_argument("--token", help="dùng sẵn API token")
    sp.add_parser("whoami")
    p = sp.add_parser("stats"); p.add_argument("--days", type=int, default=30)

    c = sp.add_parser("customers", aliases=["kh"]).add_subparsers(dest="sub", required=True)
    p = c.add_parser("list"); p.add_argument("q", nargs="?"); p.add_argument("--stage"); p.add_argument("--tag"); p.add_argument("--limit", type=int, default=50)
    p = c.add_parser("show"); p.add_argument("id", type=int)
    p = c.add_parser("create"); p.add_argument("--name", required=True); p.add_argument("--phone"); p.add_argument("--email"); p.add_argument("--address"); p.add_argument("--tags")
    p = c.add_parser("update"); p.add_argument("id", type=int); p.add_argument("fields", nargs="+", help="key=value (name, phone, email, address, stage, tags, notes)")
    p = c.add_parser("note"); p.add_argument("id", type=int); p.add_argument("text")
    p = c.add_parser("merge"); p.add_argument("keep", type=int); p.add_argument("drop", type=int)

    o = sp.add_parser("orders", aliases=["don"]).add_subparsers(dest="sub", required=True)
    p = o.add_parser("list"); p.add_argument("--status"); p.add_argument("--source"); p.add_argument("--q"); p.add_argument("--since"); p.add_argument("--limit", type=int, default=30)
    p = o.add_parser("show"); p.add_argument("ref")
    p = o.add_parser("create", help="tmt orders create --name A --phone 09.. --address .. --item sku:2:Đỏ:Tên")
    p.add_argument("--customer-id", type=int); p.add_argument("--name"); p.add_argument("--phone"); p.add_argument("--address")
    p.add_argument("--item", action="append", required=True); p.add_argument("--payment", default="cod")
    p.add_argument("--source", default="manual"); p.add_argument("--ship-fee", type=int); p.add_argument("--discount", type=int); p.add_argument("--note")
    p = o.add_parser("status"); p.add_argument("ref"); p.add_argument("status"); p.add_argument("--note"); p.add_argument("--force", action="store_true")
    p = o.add_parser("update"); p.add_argument("ref"); p.add_argument("fields", nargs="+", help="key=value (tracking_code, carrier, payment_status, discount, note…)")

    i = sp.add_parser("inbox").add_subparsers(dest="sub", required=True)
    p = i.add_parser("list"); p.add_argument("--channel"); p.add_argument("--unread", action="store_true"); p.add_argument("--all", action="store_true")
    p = i.add_parser("show"); p.add_argument("id", type=int)
    p = i.add_parser("reply"); p.add_argument("id", type=int); p.add_argument("text")
    p = i.add_parser("close"); p.add_argument("id", type=int)

    pr = sp.add_parser("products", aliases=["sp"]).add_subparsers(dest="sub", required=True)
    p = pr.add_parser("list"); p.add_argument("q", nargs="?"); p.add_argument("--category"); p.add_argument("--all", action="store_true")
    p = pr.add_parser("import", help="nhập từ js/data.js của website"); p.add_argument("file", nargs="?", default="js/data.js")
    p = pr.add_parser("update"); p.add_argument("sku"); p.add_argument("fields", nargs="+", help="key=value (price, cost, active, name…)")

    po = sp.add_parser("posts").add_subparsers(dest="sub", required=True)
    p = po.add_parser("list"); p.add_argument("--status")
    p = po.add_parser("create"); p.add_argument("--channels", required=True, help="facebook,instagram,pinterest")
    p.add_argument("--body"); p.add_argument("--product"); p.add_argument("--image"); p.add_argument("--link"); p.add_argument("--title")
    p.add_argument("--at", help="giờ đăng (giờ VN), vd 2026-12-10T20:00"); p.add_argument("--now", action="store_true")
    p = po.add_parser("publish"); p.add_argument("id", type=int)

    ch = sp.add_parser("channels").add_subparsers(dest="sub", required=True)
    ch.add_parser("status")
    p = ch.add_parser("set"); p.add_argument("name"); p.add_argument("fields", nargs="+", help="key=value")
    p = ch.add_parser("test"); p.add_argument("name")

    p = sp.add_parser("sync", help="kéo đơn TikTok Shop/Shopee"); p.add_argument("--channel")
    t = sp.add_parser("tasks").add_subparsers(dest="sub", required=True)
    p = t.add_parser("list"); p.add_argument("--all", action="store_true")
    p = t.add_parser("add"); p.add_argument("title"); p.add_argument("--customer-id", type=int); p.add_argument("--order-id", type=int); p.add_argument("--due")
    p = t.add_parser("done"); p.add_argument("id", type=int)
    return ap


def run(a, cl: Client, out):
    cmd, sub = a.cmd, getattr(a, "sub", None)
    cmd = {"kh": "customers", "don": "orders", "sp": "products"}.get(cmd, cmd)
    if cmd == "whoami":
        return out(cl.get("/api/me"), lambda d: print(f"{d['user']['username'] if d['user'] else 'api'} @ {cl.url} ({d['kind']})"))
    if cmd == "stats":
        def show(d):
            print(f"{d['days']} ngày: {d['orders']} đơn, doanh thu {vnd(d['revenue'])}, TB {vnd(d['avg_order'])}")
            print(f"Cần xử lý: {d['to_process']} đơn | Tin chưa đọc: {d['unread_conversations']} | Việc mở: {d['open_tasks']} | "
                  f"Khách: {d['customers']} (+{d['new_customers']})")
            table(d["by_source"], [("source", "Nguồn"), ("orders", "Đơn"), ("revenue", "Doanh thu")])
        return out(cl.get("/api/stats", days=a.days), show)
    if cmd == "customers":
        if sub == "list":
            return out(cl.get("/api/customers", q=a.q, stage=a.stage, tag=a.tag, limit=a.limit),
                       lambda d: table(d, [("id", "ID"), ("name", "Tên"), ("phone", "SĐT"), ("stage", "Nhóm"),
                                           ("orders_count", "Đơn"), ("total_spent", "Chi tiêu"), ("source", "Nguồn")]))
        if sub == "show":
            def show(c):
                print(f"#{c['id']} {c['name'] or '(chưa tên)'} — {c['stage']} — {c['phone'] or ''} {c['email'] or ''}")
                print(f"Địa chỉ: {c['address'] or '-'} | Tags: {', '.join(c['tags']) or '-'} | {c['orders_count']} đơn, {vnd(c['total_spent'])}")
                if c["identities"]:
                    print("Kênh: " + ", ".join(f"{x['channel']}:{x['external_id']}" for x in c["identities"]))
                if c.get("notes"):
                    print("Ghi chú: " + c["notes"])
                print("\nĐơn gần đây:"); table(c["orders"], [("code", "Mã"), ("status", "TT"), ("total", "Tổng"), ("created_at", "Ngày")])
                print("\nHoạt động:"); table(c["activities"][:10], [("at", "Lúc"), ("kind", "Loại"), ("text", "Nội dung")])
            return out(cl.get(f"/api/customers/{a.id}"), show)
        if sub == "create":
            return out(cl.post("/api/customers", {"name": a.name, "phone": a.phone, "email": a.email, "address": a.address,
                                                  "tags": a.tags}), lambda c: print(f"Đã tạo khách #{c['id']}"))
        if sub == "update":
            return out(cl.patch(f"/api/customers/{a.id}", kv(a.fields)), lambda c: print(f"Đã cập nhật #{c['id']}"))
        if sub == "note":
            return out(cl.post(f"/api/customers/{a.id}/notes", {"text": a.text}), lambda _: print("Đã ghi chú"))
        if sub == "merge":
            return out(cl.post("/api/customers/merge", {"keep": a.keep, "drop": a.drop}), lambda c: print(f"Đã gộp vào #{c['id']}"))
    if cmd == "orders":
        if sub == "list":
            return out(cl.get("/api/orders", status=a.status, source=a.source, q=a.q, since=a.since, limit=a.limit),
                       lambda d: table(d, [("code", "Mã"), ("source", "Nguồn"), ("status", "TT"), ("total", "Tổng"),
                                           ("ship_name", "Khách"), ("ship_phone", "SĐT"), ("created_at", "Ngày")]))
        if sub == "show":
            def show(o):
                print(f"{o['code']} [{o['source']}] {o['status']} — {o['payment_method']}/{o['payment_status']}")
                print(f"Giao: {o['ship_name']} · {o['ship_phone']} · {o['ship_address']}")
                table(o["items"], [("qty", "SL"), ("name", "Sản phẩm"), ("color", "Màu"), ("personalization", "In chữ"), ("unit_price", "Đơn giá")])
                print(f"Tạm tính {vnd(o['subtotal'])} + ship {vnd(o['shipping_fee'])} - giảm {vnd(o['discount'])} = {vnd(o['total'])}")
                if o.get("tracking_code"):
                    print(f"Vận đơn: {o.get('carrier') or ''} {o['tracking_code']}")
                print("Bước tiếp: " + (", ".join(o["next_statuses"]) or "—"))
                for e in o["events"]:
                    print(f"  {e['at']} {e['status'] or ''} {e['note'] or ''} ({e['actor'] or ''})")
            return out(cl.get(f"/api/orders/{a.ref}"), show)
        if sub == "create":
            body = {"items": parse_items(a.item), "payment_method": a.payment, "source": a.source, "note": a.note}
            if a.customer_id:
                body["customer_id"] = a.customer_id
            else:
                body["customer"] = {"name": a.name, "phone": a.phone, "address": a.address}
            if a.ship_fee is not None:
                body["shipping_fee"] = a.ship_fee
            if a.discount is not None:
                body["discount"] = a.discount
            return out(cl.post("/api/orders", body), lambda o: print(f"Đã tạo {o['code']} — {vnd(o['total'])}"))
        if sub == "status":
            return out(cl.post(f"/api/orders/{a.ref}/status", {"status": a.status, "note": a.note, "force": a.force}),
                       lambda o: print(f"{o['code']} → {o['status']}"))
        if sub == "update":
            return out(cl.patch(f"/api/orders/{a.ref}", kv(a.fields)), lambda o: print(f"Đã cập nhật {o['code']}"))
    if cmd == "inbox":
        if sub == "list":
            return out(cl.get("/api/conversations", channel=a.channel, unread=a.unread or None, status="all" if a.all else "open"),
                       lambda d: table(d, [("id", "ID"), ("channel", "Kênh"), ("customer_name", "Khách"), ("unread", "Mới"),
                                           ("preview", "Tin cuối"), ("last_message_at", "Lúc")]))
        if sub == "show":
            def show(v):
                print(f"#{v['id']} {v['channel']} — {v['customer_name'] or v['thread_id']} (khách #{v['customer_id']})")
                for m in v["messages"]:
                    who = "←" if m["direction"] == "in" else "→"
                    st = f" [{m['status']}{': ' + m['error'] if m['error'] else ''}]" if m["direction"] == "out" and m["status"] != "sent" else ""
                    print(f"{m['at']} {who} {m['text']}{st}")
            return out(cl.get(f"/api/conversations/{a.id}"), show)
        if sub == "reply":
            return out(cl.post(f"/api/conversations/{a.id}/reply", {"text": a.text}),
                       lambda m: print("Đã gửi" if m["status"] == "sent" else f"Chưa gửi được: {m['error']}"))
        if sub == "close":
            return out(cl.post(f"/api/conversations/{a.id}/status", {"status": "closed"}), lambda _: print("Đã đóng"))
    if cmd == "products":
        if sub == "list":
            return out(cl.get("/api/products", q=a.q, category=a.category, active=None if a.all else True),
                       lambda d: table(d, [("sku", "SKU"), ("name", "Tên"), ("category", "Nhóm"), ("price", "Giá"), ("active", "Bán")]))
        if sub == "import":
            text = Path(a.file).read_text(encoding="utf-8")
            return out(cl.post("/api/products/import", {"data_js": text}),
                       lambda r: print(f"Nhập {r['total']} sản phẩm: {r['created']} mới, {r['updated']} cập nhật"))
        if sub == "update":
            f = kv(a.fields)
            for k in ("price", "cost", "active", "personalizable"):
                if k in f:
                    f[k] = int(f[k])
            return out(cl.patch(f"/api/products/{a.sku}", f), lambda p: print(f"Đã cập nhật {p['sku']}: {vnd(p['price'])}"))
    if cmd == "posts":
        if sub == "list":
            return out(cl.get("/api/posts", status=a.status),
                       lambda d: table(d, [("id", "ID"), ("status", "TT"), ("channels", "Kênh"), ("title", "Tiêu đề"), ("scheduled_at", "Lịch")]))
        if sub == "create":
            body = {"channels": a.channels, "body": a.body, "product_sku": a.product, "image_url": a.image, "link": a.link,
                    "title": a.title, "scheduled_at": a.at, "publish_now": a.now}
            return out(cl.post("/api/posts", body), lambda p: print(f"Bài #{p['id']}: {p['status']} {json.dumps(p['results'], ensure_ascii=False)}"))
        if sub == "publish":
            return out(cl.post(f"/api/posts/{a.id}/publish"), lambda p: print(f"Bài #{p['id']}: {p['status']} {json.dumps(p['results'], ensure_ascii=False)}"))
    if cmd == "channels":
        if sub == "status":
            return out(cl.get("/api/channels"), lambda d: table(
                [{**c, "ok": "✓" if c["configured"] else "✗", "missing": ", ".join(c["missing"])} for c in d],
                [("name", "Kênh"), ("label", "Tên"), ("ok", "OK"), ("caps", "Khả năng"), ("missing", "Thiếu")]))
        if sub == "set":
            return out(cl.put(f"/api/channels/{a.name}", kv(a.fields)),
                       lambda c: print(f"{c['label']}: {'đã đủ cấu hình' if c['configured'] else 'còn thiếu ' + ', '.join(c['missing'])}"))
        if sub == "test":
            return out(cl.post(f"/api/channels/{a.name}/test"), lambda r: print(json.dumps(r, ensure_ascii=False)))
    if cmd == "sync":
        return out(cl.post("/api/sync", channel=a.channel), lambda r: print(json.dumps(r, ensure_ascii=False, indent=1)))
    if cmd == "tasks":
        if sub == "list":
            return out(cl.get("/api/tasks", include_done=a.all or None),
                       lambda d: table(d, [("id", "ID"), ("title", "Việc"), ("due_at", "Hạn"), ("customer_name", "Khách"),
                                           ("order_code", "Đơn"), ("done", "Xong")]))
        if sub == "add":
            return out(cl.post("/api/tasks", {"title": a.title, "customer_id": a.customer_id, "order_id": a.order_id, "due_at": a.due}),
                       lambda t: print(f"Đã thêm việc #{t['id']}"))
        if sub == "done":
            return out(cl.patch(f"/api/tasks/{a.id}", {"done": True}), lambda _: print("Xong"))


def main(argv=None):
    a = build().parse_args(argv)
    if a.cmd == "login":
        conf = load_conf()
        url = (a.url or conf.get("url")).rstrip("/")
        if a.token:
            token = a.token
        else:
            user = a.username or input("Tên đăng nhập: ")
            pw = getpass.getpass("Mật khẩu: ")
            try:
                s = Client(url, None).post("/api/auth/login", {"username": user, "password": pw})
                token = Client(url, s["token"]).post("/api/tokens", {"name": "cli"})["token"]
                Client(url, s["token"]).post("/api/auth/logout")
            except ApiError as e:
                sys.exit(f"Lỗi: {e.msg}")
        try:
            me = Client(url, token).get("/api/me")
        except ApiError as e:
            sys.exit(f"Token không dùng được: {e.msg}")
        save_conf({"url": url, "token": token})
        print(f"Đã đăng nhập {url} ({me['user']['username'] if me['user'] else 'api'}). Cấu hình lưu ở ~/.config/tmt-craft/cli.json")
        return
    cl = Client(a.url)
    if not cl.token:
        sys.exit("Chưa đăng nhập: chạy `tmt login` hoặc đặt TMT_TOKEN")

    def out(data, pretty):
        if a.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            pretty(data)
    try:
        run(a, cl, out)
    except ApiError as e:
        sys.exit(f"Lỗi: {e.msg}")


if __name__ == "__main__":
    main()
