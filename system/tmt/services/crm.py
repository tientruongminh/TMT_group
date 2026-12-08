"""Customers, their channel identities, notes/activities and follow-up tasks."""
from __future__ import annotations

from ..db import all_, one, tx
from ..util import Err, clip, fold, jdump, jload, norm_phone, norm_ts, now

STAGES = ("lead", "customer", "vip", "lost")
VIP_SPEND = 2_000_000


def _search(c: dict) -> str:
    return fold(" ".join(str(c.get(k) or "") for k in ("name", "phone", "email", "address")))


def _out(c: dict | None) -> dict | None:
    if c:
        c["tags"] = jload(c.get("tags"), [])
        c.pop("search", None)
    return c


def list_customers(con, q: str | None = None, stage: str | None = None, tag: str | None = None,
                   limit: int = 50, offset: int = 0) -> list[dict]:
    where, args = [], []
    if q:
        where.append("(search LIKE ? OR id IN (SELECT customer_id FROM identities WHERE display_name LIKE ?))")
        args += [f"%{fold(q)}%", f"%{q}%"]
    if stage:
        where.append("stage=?"); args.append(stage)
    if tag:
        where.append("EXISTS (SELECT 1 FROM json_each(customers.tags) WHERE value=?)"); args.append(tag)
    sql = "SELECT * FROM customers" + (" WHERE " + " AND ".join(where) if where else "")
    sql += " ORDER BY COALESCE(last_contact_at, created_at) DESC LIMIT ? OFFSET ?"
    return [_out(c) for c in all_(con, sql, (*args, min(limit, 500), offset))]


def get_customer(con, cid: int, full: bool = True) -> dict:
    c = _out(one(con, "SELECT * FROM customers WHERE id=?", (cid,)))
    if not c:
        raise Err(404, f"Không có khách hàng #{cid}")
    if full:
        c["identities"] = all_(con, "SELECT channel, external_id, display_name FROM identities WHERE customer_id=?", (cid,))
        c["orders"] = all_(con, "SELECT id, code, source, status, total, created_at FROM orders WHERE customer_id=? "
                                "ORDER BY created_at DESC LIMIT 20", (cid,))
        c["conversations"] = all_(con, "SELECT id, channel, status, unread, last_message_at, preview FROM conversations "
                                       "WHERE customer_id=? ORDER BY last_message_at DESC", (cid,))
        c["activities"] = all_(con, "SELECT id, kind, text, author, at FROM activities WHERE customer_id=? "
                                    "ORDER BY at DESC LIMIT 50", (cid,))
        c["tasks"] = all_(con, "SELECT id, title, due_at, done FROM tasks WHERE customer_id=? ORDER BY done, due_at", (cid,))
    return c


def find(con, phone=None, email=None, identity: tuple[str, str] | None = None) -> int | None:
    if identity:
        r = one(con, "SELECT customer_id FROM identities WHERE channel=? AND external_id=?", identity)
        if r:
            return r["customer_id"]
    p = norm_phone(phone)
    if p:
        r = one(con, "SELECT id FROM customers WHERE phone=?", (p,))
        if r:
            return r["id"]
    if email:
        r = one(con, "SELECT id FROM customers WHERE lower(email)=lower(?)", (email.strip(),))
        if r:
            return r["id"]
    return None


def upsert(con, *, name=None, phone=None, email=None, address=None, source=None,
           identity: tuple[str, str] | None = None, identity_name: str | None = None) -> int:
    """Find a customer by channel identity, phone or email; create one if none matches.
    Existing fields are only filled in when empty, never overwritten."""
    phone, name, email, address = norm_phone(phone), clip(name, 120) or None, clip(email, 160) or None, clip(address, 400) or None
    with tx(con):
        cid = find(con, phone, email, identity)
        t = now()
        if cid is None:
            rec = {"name": name or identity_name, "phone": phone, "email": email, "address": address}
            cid = con.execute(
                "INSERT INTO customers(name,phone,email,address,source,search,last_contact_at,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (rec["name"], phone, email, address, source, _search(rec), t, t, t)).lastrowid
        else:
            c = one(con, "SELECT * FROM customers WHERE id=?", (cid,))
            upd = {k: v for k, v in {"name": name or identity_name, "email": email, "address": address}.items()
                   if v and not c[k]}
            if phone and not c["phone"] and not one(con, "SELECT 1 FROM customers WHERE phone=?", (phone,)):
                upd["phone"] = phone
            c.update(upd)
            sets = "".join(f"{k}=?," for k in upd)
            con.execute(f"UPDATE customers SET {sets} search=?, last_contact_at=?, updated_at=? WHERE id=?",
                        (*upd.values(), _search(c), t, t, cid))
        if identity:
            con.execute("INSERT OR IGNORE INTO identities(customer_id,channel,external_id,display_name,created_at) "
                        "VALUES(?,?,?,?,?)", (cid, identity[0], identity[1], identity_name, t))
    return cid


def create(con, data: dict) -> dict:
    if not (data.get("name") or data.get("phone") or data.get("email")):
        raise Err(400, "Cần ít nhất tên, số điện thoại hoặc email")
    if data.get("phone") and not norm_phone(data["phone"]):
        raise Err(400, "Số điện thoại không hợp lệ")
    if find(con, data.get("phone"), data.get("email")):
        raise Err(409, "Đã có khách hàng với số điện thoại/email này")
    cid = upsert(con, name=data.get("name"), phone=data.get("phone"), email=data.get("email"),
                 address=data.get("address"), source=data.get("source") or "manual")
    rest = {k: data[k] for k in ("stage", "tags", "notes") if data.get(k) is not None}
    return update(con, cid, rest) if rest else get_customer(con, cid)


def update(con, cid: int, data: dict) -> dict:
    c = get_customer(con, cid, full=False)
    upd = {}
    for k in ("name", "email", "address", "notes"):
        if k in data:
            upd[k] = clip(data[k], 4000 if k == "notes" else 400) or None
    if "phone" in data:
        p = norm_phone(data["phone"]) if data["phone"] else None
        if data["phone"] and not p:
            raise Err(400, "Số điện thoại không hợp lệ")
        if p and one(con, "SELECT 1 FROM customers WHERE phone=? AND id<>?", (p, cid)):
            raise Err(409, "Số điện thoại này đã thuộc khách hàng khác (dùng merge để gộp)")
        upd["phone"] = p
    if "stage" in data:
        if data["stage"] not in STAGES:
            raise Err(400, f"stage phải là một trong {', '.join(STAGES)}")
        upd["stage"] = data["stage"]
    if "tags" in data:
        tags = data["tags"]
        if isinstance(tags, str):
            tags = [t for t in (x.strip() for x in tags.split(",")) if t]
        upd["tags"] = jdump(sorted({clip(t, 40) for t in tags}))
    if not upd:
        return get_customer(con, cid)
    merged = {**c, **upd}
    sets = "".join(f"{k}=?," for k in upd)
    con.execute(f"UPDATE customers SET {sets} search=?, updated_at=? WHERE id=?", (*upd.values(), _search(merged), now(), cid))
    return get_customer(con, cid)


def add_activity(con, cid: int, text: str, kind: str = "note", author: str | None = None) -> dict:
    get_customer(con, cid, full=False)
    text = clip(text, 4000)
    if not text:
        raise Err(400, "Nội dung ghi chú trống")
    aid = con.execute("INSERT INTO activities(customer_id,kind,text,author,at) VALUES(?,?,?,?,?)",
                      (cid, clip(kind, 30), text, author, now())).lastrowid
    con.execute("UPDATE customers SET last_contact_at=? WHERE id=?", (now(), cid))
    return one(con, "SELECT * FROM activities WHERE id=?", (aid,))


def merge(con, keep: int, drop: int) -> dict:
    """Merge customer `drop` into `keep` (e.g. the same person on Facebook and Zalo)."""
    if keep == drop:
        raise Err(400, "Hai id giống nhau")
    a, b = get_customer(con, keep, False), get_customer(con, drop, False)
    with tx(con):
        for tbl in ("identities", "orders", "conversations", "activities", "tasks"):
            con.execute(f"UPDATE {tbl} SET customer_id=? WHERE customer_id=?", (keep, drop))
        fill = {k: b[k] for k in ("name", "phone", "email", "address", "notes") if b[k] and not a[k]}
        tags = sorted(set(a["tags"]) | set(b["tags"]))
        con.execute("DELETE FROM customers WHERE id=?", (drop,))
        merged = {**a, **fill}
        sets = "".join(f"{k}=?," for k in fill)
        con.execute(f"UPDATE customers SET {sets} tags=?, search=?, updated_at=? WHERE id=?",
                    (*fill.values(), jdump(tags), _search(merged), now(), keep))
        refresh_stats(con, keep)
    add_activity(con, keep, f"Đã gộp khách hàng #{drop} ({b['name'] or b['phone'] or ''}) vào hồ sơ này", "system")
    return get_customer(con, keep)


def refresh_stats(con, cid: int | None) -> None:
    if not cid:
        return
    r = one(con, "SELECT COUNT(*) n, COALESCE(SUM(total),0) s FROM orders WHERE customer_id=? "
                 "AND status NOT IN ('cancelled','returned')", (cid,))
    c = one(con, "SELECT stage FROM customers WHERE id=?", (cid,))
    if not c:
        return
    stage = c["stage"]
    if r["n"] and stage == "lead":
        stage = "customer"
    if r["s"] >= VIP_SPEND and stage == "customer":
        stage = "vip"
    con.execute("UPDATE customers SET orders_count=?, total_spent=?, stage=?, updated_at=? WHERE id=?",
                (r["n"], r["s"], stage, now(), cid))


# ── tasks ──
def add_task(con, title: str, customer_id=None, order_id=None, due_at=None) -> dict:
    title = clip(title, 300)
    if not title:
        raise Err(400, "Tiêu đề công việc trống")
    if customer_id:
        get_customer(con, customer_id, False)
    tid = con.execute("INSERT INTO tasks(title,customer_id,order_id,due_at,created_at) VALUES(?,?,?,?,?)",
                      (title, customer_id, order_id, norm_ts(due_at), now())).lastrowid
    return one(con, "SELECT * FROM tasks WHERE id=?", (tid,))


def list_tasks(con, include_done: bool = False, due_before: str | None = None) -> list[dict]:
    where, args = ([] if include_done else ["t.done=0"]), []
    if due_before:
        where.append("t.due_at IS NOT NULL AND t.due_at<=?"); args.append(norm_ts(due_before))
    sql = ("SELECT t.*, c.name customer_name, o.code order_code FROM tasks t "
           "LEFT JOIN customers c ON c.id=t.customer_id LEFT JOIN orders o ON o.id=t.order_id"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY t.done, t.due_at IS NULL, t.due_at LIMIT 200")
    return all_(con, sql, args)


def complete_task(con, tid: int, done: bool = True) -> dict:
    if not con.execute("UPDATE tasks SET done=?, done_at=? WHERE id=?", (int(done), now() if done else None, tid)).rowcount:
        raise Err(404, f"Không có công việc #{tid}")
    return one(con, "SELECT * FROM tasks WHERE id=?", (tid,))
