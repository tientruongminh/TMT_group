"""Orders from every channel (web, manual, Shopee, TikTok Shop, chat) with a status pipeline."""
from __future__ import annotations

from ..db import all_, one, tx
from ..util import Err, clip, code, jdump, jload, norm_phone, norm_ts, now
from . import catalog, crm, settings

STATUSES = ("new", "confirmed", "printing", "shipping", "delivered", "cancelled", "returned")
FLOW = {
    "new": ("confirmed", "cancelled"),
    "confirmed": ("printing", "cancelled"),
    "printing": ("shipping", "cancelled"),
    "shipping": ("delivered", "returned"),
    "delivered": ("returned",),
    "cancelled": (),
    "returned": (),
}
LABELS = {"new": "Mới", "confirmed": "Đã xác nhận", "printing": "Đang in", "shipping": "Đang giao",
          "delivered": "Đã giao", "cancelled": "Đã hủy", "returned": "Hoàn trả"}
PAY_METHODS = ("cod", "bank", "marketplace", "cash")
PAY_STATUSES = ("unpaid", "paid", "refunded")
MAX_QTY = 50


def _items(con, items: list[dict], trust_prices: bool) -> list[dict]:
    if not items:
        raise Err(400, "Đơn hàng chưa có sản phẩm")
    if len(items) > 40:
        raise Err(400, "Tối đa 40 dòng sản phẩm mỗi đơn")
    out = []
    for it in items:
        qty = int(it.get("qty") or 1)
        if not 1 <= qty <= MAX_QTY:
            raise Err(400, f"Số lượng phải từ 1 đến {MAX_QTY}")
        sku = it.get("sku")
        p = one(con, "SELECT sku,name,price,active,personalizable FROM products WHERE sku=?", (sku,)) if sku else None
        if sku and not p and not trust_prices:
            raise Err(400, f"Không có sản phẩm {sku!r}")
        if p and not p["active"] and not trust_prices:
            raise Err(400, f"Sản phẩm {p['name']} đang ngừng bán")
        price = int(it["unit_price"]) if trust_prices and it.get("unit_price") is not None else (p["price"] if p else None)
        if price is None or price < 0:
            raise Err(400, f"Thiếu giá cho dòng {it.get('name') or sku!r}")
        text = clip(it.get("text") or it.get("personalization"), 60)
        out.append({"sku": sku, "name": clip(it.get("name") or (p and p["name"]) or sku, 200), "qty": qty,
                    "unit_price": price, "color": clip(it.get("color"), 60) or None, "personalization": text or None})
    return out


def _ship_fee(con, subtotal: int) -> int:
    s = settings.shop(con)
    return 0 if subtotal >= int(s["free_ship_from"]) else int(s["ship_fee"])


def create(con, data: dict, *, source: str = "manual", trust_prices: bool = True, actor: str | None = None) -> dict:
    """data: customer_id | customer{name,phone,email,address}, items[{sku,qty,color,text,unit_price?,name?}],
    payment_method, shipping_fee?, discount?, ship_name/phone/address?, note, external_id?, created_at?"""
    items = _items(con, data.get("items") or [], trust_prices)
    pm = data.get("payment_method") or "cod"
    if pm not in PAY_METHODS:
        raise Err(400, f"payment_method phải là một trong {', '.join(PAY_METHODS)}")
    cust = data.get("customer") or {}
    cid = data.get("customer_id")
    if cid:
        crm.get_customer(con, cid, False)
    elif cust:
        if cust.get("phone") and not norm_phone(cust["phone"]):
            raise Err(400, "Số điện thoại không hợp lệ")
        cid = crm.upsert(con, name=cust.get("name"), phone=cust.get("phone"), email=cust.get("email"),
                         address=cust.get("address"), source=source,
                         identity=tuple(cust["identity"]) if cust.get("identity") else None)
    subtotal = sum(i["qty"] * i["unit_price"] for i in items)
    fee = int(data["shipping_fee"]) if trust_prices and data.get("shipping_fee") is not None else _ship_fee(con, subtotal)
    discount = int(data.get("discount") or 0) if trust_prices else 0
    total = max(0, subtotal + fee - discount)
    c = crm.get_customer(con, cid, False) if cid else {}
    t = norm_ts(data.get("created_at")) or now()
    with tx(con):
        for _ in range(5):
            oc = code("TMT")
            if not one(con, "SELECT 1 FROM orders WHERE code=?", (oc,)):
                break
        oid = con.execute(
            "INSERT INTO orders(code,customer_id,source,external_id,status,payment_method,payment_status,subtotal,"
            "shipping_fee,discount,total,ship_name,ship_phone,ship_address,note,lang,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (oc, cid, source, data.get("external_id"), data.get("status") or "new", pm,
             data.get("payment_status") or ("paid" if pm == "marketplace" else "unpaid"), subtotal, fee, discount, total,
             clip(data.get("ship_name") or cust.get("name") or c.get("name"), 120) or None,
             norm_phone(data.get("ship_phone") or cust.get("phone")) or c.get("phone"),
             clip(data.get("ship_address") or cust.get("address") or c.get("address"), 400) or None,
             clip(data.get("note"), 1000) or None, data.get("lang"), t, t)).lastrowid
        con.executemany("INSERT INTO order_items(order_id,sku,name,qty,unit_price,color,personalization) VALUES(?,?,?,?,?,?,?)",
                        [(oid, i["sku"], i["name"], i["qty"], i["unit_price"], i["color"], i["personalization"]) for i in items])
        con.execute("INSERT INTO order_events(order_id,status,note,actor,at) VALUES(?,?,?,?,?)",
                    (oid, data.get("status") or "new", f"Tạo đơn từ {source}", actor, t))
        crm.refresh_stats(con, cid)
    return get(con, oid)


def get(con, ref) -> dict:
    o = one(con, "SELECT * FROM orders WHERE id=? OR code=?", (ref if str(ref).isdigit() else -1, str(ref)))
    if not o:
        raise Err(404, f"Không có đơn {ref}")
    o["items"] = all_(con, "SELECT sku,name,qty,unit_price,color,personalization FROM order_items WHERE order_id=?", (o["id"],))
    o["events"] = all_(con, "SELECT status,note,actor,at FROM order_events WHERE order_id=? ORDER BY id", (o["id"],))
    o["customer"] = one(con, "SELECT id,name,phone,email,stage FROM customers WHERE id=?", (o["customer_id"],)) if o["customer_id"] else None
    o["next_statuses"] = list(FLOW.get(o["status"], ()))
    return o


def list_orders(con, status=None, source=None, customer_id=None, q=None, since=None, until=None,
                limit=50, offset=0) -> list[dict]:
    where, args = [], []
    if status:
        st = [s.strip() for s in str(status).split(",")]
        where.append(f"o.status IN ({','.join('?' * len(st))})"); args += st
    if source:
        where.append("o.source=?"); args.append(source)
    if customer_id:
        where.append("o.customer_id=?"); args.append(customer_id)
    if q:
        where.append("(o.code LIKE ? OR o.ship_phone LIKE ? OR o.ship_name LIKE ? OR o.external_id LIKE ?)")
        args += [f"%{q}%"] * 4
    if since:
        where.append("o.created_at>=?"); args.append(norm_ts(since))
    if until:
        where.append("o.created_at<?"); args.append(norm_ts(until))
    sql = ("SELECT o.id,o.code,o.source,o.external_id,o.status,o.payment_method,o.payment_status,o.total,o.ship_name,"
           "o.ship_phone,o.customer_id,c.name customer_name,o.created_at,"
           "(SELECT COUNT(*) FROM order_items i WHERE i.order_id=o.id) lines "
           "FROM orders o LEFT JOIN customers c ON c.id=o.customer_id"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY o.created_at DESC LIMIT ? OFFSET ?")
    return all_(con, sql, (*args, min(limit, 500), offset))


def set_status(con, ref, status: str, note: str | None = None, actor: str | None = None, force: bool = False) -> dict:
    if status not in STATUSES:
        raise Err(400, f"Trạng thái phải là một trong {', '.join(STATUSES)}")
    o = get(con, ref)
    if status == o["status"]:
        return o
    if not force and status not in FLOW[o["status"]]:
        nxt = ", ".join(FLOW[o["status"]]) or "không còn bước nào"
        raise Err(409, f"Không thể chuyển {o['status']} → {status}. Bước tiếp theo hợp lệ: {nxt} (hoặc dùng force)")
    with tx(con):
        pay = o["payment_status"]
        if status == "delivered" and o["payment_method"] in ("cod", "cash"):
            pay = "paid"
        con.execute("UPDATE orders SET status=?, payment_status=?, updated_at=? WHERE id=?", (status, pay, now(), o["id"]))
        con.execute("INSERT INTO order_events(order_id,status,note,actor,at) VALUES(?,?,?,?,?)",
                    (o["id"], status, clip(note, 500) or None, actor, now()))
        crm.refresh_stats(con, o["customer_id"])
    return get(con, o["id"])


def update(con, ref, data: dict, actor: str | None = None) -> dict:
    o = get(con, ref)
    upd = {}
    for k, n in (("ship_name", 120), ("ship_address", 400), ("carrier", 60), ("tracking_code", 80), ("note", 1000)):
        if k in data:
            upd[k] = clip(data[k], n) or None
    if "ship_phone" in data:
        upd["ship_phone"] = norm_phone(data["ship_phone"])
    if "payment_status" in data:
        if data["payment_status"] not in PAY_STATUSES:
            raise Err(400, f"payment_status phải là một trong {', '.join(PAY_STATUSES)}")
        upd["payment_status"] = data["payment_status"]
    if "discount" in data:
        upd["discount"] = int(data["discount"])
        upd["total"] = max(0, o["subtotal"] + o["shipping_fee"] - upd["discount"])
    if "shipping_fee" in data:
        upd["shipping_fee"] = int(data["shipping_fee"])
        upd["total"] = max(0, o["subtotal"] + upd["shipping_fee"] - upd.get("discount", o["discount"]))
    if not upd:
        return o
    with tx(con):
        sets = "".join(f"{k}=?," for k in upd)
        con.execute(f"UPDATE orders SET {sets} updated_at=? WHERE id=?", (*upd.values(), now(), o["id"]))
        con.execute("INSERT INTO order_events(order_id,status,note,actor,at) VALUES(?,?,?,?,?)",
                    (o["id"], None, "Cập nhật: " + ", ".join(upd), actor, now()))
        crm.refresh_stats(con, o["customer_id"])
    return get(con, o["id"])


def import_external(con, source: str, ext: dict) -> tuple[dict, bool]:
    """Idempotent import of a marketplace order. ext: external_id, status, items, buyer{name,phone,address,id},
    total?, shipping_fee?, created_at?. Returns (order, created)."""
    ex = one(con, "SELECT id, status FROM orders WHERE source=? AND external_id=?", (source, str(ext["external_id"])))
    if ex:
        st = ext.get("status")
        if st and st != ex["status"] and st in STATUSES:
            return set_status(con, ex["id"], st, f"Đồng bộ từ {source}", actor=source, force=True), False
        return get(con, ex["id"]), False
    b = ext.get("buyer") or {}
    data = {
        "external_id": str(ext["external_id"]), "items": ext["items"], "payment_method": "marketplace",
        "shipping_fee": ext.get("shipping_fee", 0), "status": ext.get("status") if ext.get("status") in STATUSES else "new",
        "created_at": ext.get("created_at"), "note": ext.get("note"),
        "customer": {"name": b.get("name"), "phone": b.get("phone"), "address": b.get("address"),
                     "identity": (source, str(b["id"])) if b.get("id") else None},
        "ship_name": b.get("name"), "ship_phone": b.get("phone"), "ship_address": b.get("address"),
    }
    o = create(con, data, source=source, trust_prices=True, actor=source)
    if ext.get("total") is not None and int(ext["total"]) != o["total"]:
        con.execute("UPDATE orders SET total=?, discount=? WHERE id=?",
                    (int(ext["total"]), max(0, o["subtotal"] + o["shipping_fee"] - int(ext["total"])), o["id"]))
        o = get(con, o["id"])
    return o, True


def summary_text(o: dict) -> str:
    lines = [f"Đơn {o['code']} — {LABELS.get(o['status'], o['status'])}"]
    for i in o["items"]:
        extra = ", ".join(x for x in (i["color"], f"in chữ: {i['personalization']}" if i["personalization"] else None) if x)
        lines.append(f"• {i['qty']} × {i['name']}" + (f" ({extra})" if extra else "") + f" — {i['qty'] * i['unit_price']:,}₫".replace(",", "."))
    lines.append(f"Tổng: {o['total']:,}₫".replace(",", "."))
    return "\n".join(lines)
