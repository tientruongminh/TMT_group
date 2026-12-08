"""Unified inbox: conversations from website, Messenger, Instagram, Zalo OA, marketplaces."""
from __future__ import annotations

from ..db import all_, one, tx
from ..util import Err, clip, jdump, jload, norm_ts, now
from . import crm


def receive(con, *, channel: str, thread_id: str, text: str, sender_id: str | None = None, sender_name: str | None = None,
            external_id: str | None = None, at: str | None = None, attachments: list | None = None,
            phone: str | None = None, email: str | None = None) -> dict | None:
    """Store an inbound message. Returns the message, or None if it was a duplicate (webhook retry)."""
    thread_id = str(thread_id)
    t = norm_ts(at) or now()
    cid = crm.upsert(con, name=sender_name, phone=phone, email=email, source=channel,
                     identity=(channel, str(sender_id or thread_id)), identity_name=sender_name)
    with tx(con):
        conv = one(con, "SELECT * FROM conversations WHERE channel=? AND thread_id=?", (channel, thread_id))
        if conv is None:
            cv_id = con.execute(
                "INSERT INTO conversations(customer_id,channel,thread_id,recipient_id,status,unread,last_message_at,"
                "last_inbound_at,preview,created_at) VALUES(?,?,?,?, 'open', 0, ?, ?, ?, ?)",
                (cid, channel, thread_id, str(sender_id or thread_id), t, t, clip(text, 140), now())).lastrowid
        else:
            cv_id = conv["id"]
        if external_id and one(con, "SELECT 1 FROM messages WHERE conversation_id=? AND external_id=?", (cv_id, external_id)):
            return None
        mid = con.execute(
            "INSERT INTO messages(conversation_id,direction,text,attachments,external_id,status,author,at) "
            "VALUES(?, 'in', ?, ?, ?, 'received', ?, ?)",
            (cv_id, clip(text, 5000), jdump(attachments) if attachments else None, external_id, sender_name, t)).lastrowid
        con.execute("UPDATE conversations SET unread=unread+1, status='open', last_message_at=MAX(COALESCE(last_message_at,''),?),"
                    " last_inbound_at=?, preview=?, customer_id=COALESCE(customer_id,?) WHERE id=?",
                    (t, t, clip(text, 140), cid, cv_id))
        con.execute("UPDATE customers SET last_contact_at=? WHERE id=?", (t, cid))
    return one(con, "SELECT * FROM messages WHERE id=?", (mid,))


def list_conversations(con, channel=None, status="open", unread: bool | None = None, customer_id=None, q=None,
                       limit=50, offset=0) -> list[dict]:
    where, args = [], []
    if channel:
        where.append("v.channel=?"); args.append(channel)
    if status and status != "all":
        where.append("v.status=?"); args.append(status)
    if unread:
        where.append("v.unread>0")
    if customer_id:
        where.append("v.customer_id=?"); args.append(customer_id)
    if q:
        where.append("(c.name LIKE ? OR v.preview LIKE ? OR c.phone LIKE ?)"); args += [f"%{q}%"] * 3
    sql = ("SELECT v.id,v.channel,v.thread_id,v.status,v.unread,v.preview,v.last_message_at,v.last_inbound_at,"
           "v.customer_id,c.name customer_name,c.phone customer_phone FROM conversations v "
           "LEFT JOIN customers c ON c.id=v.customer_id"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY v.last_message_at DESC LIMIT ? OFFSET ?")
    return all_(con, sql, (*args, min(limit, 200), offset))


def get_conversation(con, cv_id: int, limit: int = 100, mark_read: bool = True) -> dict:
    v = one(con, "SELECT v.*, c.name customer_name, c.phone customer_phone FROM conversations v "
                 "LEFT JOIN customers c ON c.id=v.customer_id WHERE v.id=?", (cv_id,))
    if not v:
        raise Err(404, f"Không có hội thoại {cv_id}")
    msgs = all_(con, "SELECT id,direction,text,attachments,status,error,author,at FROM messages WHERE conversation_id=? "
                     "ORDER BY at DESC, id DESC LIMIT ?", (cv_id, limit))
    for m in msgs:
        m["attachments"] = jload(m["attachments"], None)
    v["messages"] = msgs[::-1]
    if mark_read and v["unread"]:
        con.execute("UPDATE conversations SET unread=0 WHERE id=?", (cv_id,))
    return v


def add_outbound(con, cv_id: int, text: str, author: str | None) -> dict:
    text = (text or "").strip()
    if not text:
        raise Err(400, "Tin nhắn trống")
    v = get_conversation(con, cv_id, 1, mark_read=False)
    t = now()
    with tx(con):
        mid = con.execute("INSERT INTO messages(conversation_id,direction,text,status,author,at) VALUES(?, 'out', ?, 'pending', ?, ?)",
                          (cv_id, clip(text, 5000), author, t)).lastrowid
        con.execute("UPDATE conversations SET last_message_at=?, preview=?, unread=0 WHERE id=?", (t, clip(text, 140), cv_id))
        if v["customer_id"]:
            con.execute("UPDATE customers SET last_contact_at=? WHERE id=?", (t, v["customer_id"]))
    return one(con, "SELECT * FROM messages WHERE id=?", (mid,))


def mark_sent(con, mid: int, ok: bool, external_id: str | None = None, error: str | None = None) -> dict:
    con.execute("UPDATE messages SET status=?, external_id=COALESCE(?,external_id), error=? WHERE id=?",
                ("sent" if ok else "failed", external_id, clip(error, 500) or None, mid))
    return one(con, "SELECT id,direction,text,status,error,author,at FROM messages WHERE id=?", (mid,))


def set_status(con, cv_id: int, status: str) -> dict:
    if status not in ("open", "closed"):
        raise Err(400, "status phải là open hoặc closed")
    get_conversation(con, cv_id, 1, mark_read=False)
    con.execute("UPDATE conversations SET status=? WHERE id=?", (status, cv_id))
    return get_conversation(con, cv_id, 20, mark_read=False)
