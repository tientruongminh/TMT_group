"""Social posts: draft → scheduled → published on Facebook, Instagram, Pinterest (per-channel results)."""
from __future__ import annotations

from ..db import all_, one
from ..util import Err, clip, jdump, jload, norm_ts, now
from . import catalog

PUBLISH_CHANNELS = ("facebook", "instagram", "pinterest")


def _out(p):
    if p:
        p["channels"] = jload(p["channels"], [])
        p["results"] = jload(p["results"], {})
    return p


def _check_channels(chs) -> list[str]:
    if isinstance(chs, str):
        chs = [c.strip() for c in chs.split(",") if c.strip()]
    chs = list(dict.fromkeys(chs or []))
    bad = [c for c in chs if c not in PUBLISH_CHANNELS]
    if bad or not chs:
        raise Err(400, f"channels phải gồm một hoặc nhiều: {', '.join(PUBLISH_CHANNELS)}")
    return chs


def create(con, data: dict, site_url: str) -> dict:
    chs = _check_channels(data.get("channels"))
    body = (data.get("body") or "").strip()
    sku = data.get("product_sku")
    image, link, title = data.get("image_url"), data.get("link"), data.get("title")
    if sku:
        p = catalog.get_product(con, sku)
        image = image or p["image"]
        link = link or catalog.product_url(site_url, sku)
        title = title or p["name"]
        body = body or f"{p['name']} — {p['price']:,}₫".replace(",", ".") + (f"\n{p['description']}" if p.get("description") else "")
    if not body:
        raise Err(400, "Bài đăng cần body hoặc product_sku")
    if ("instagram" in chs or "pinterest" in chs) and not image:
        raise Err(400, "Instagram/Pinterest cần ảnh (image_url hoặc product_sku có ảnh)")
    sched = norm_ts(data.get("scheduled_at"))
    status = "scheduled" if sched or data.get("publish") else "draft"
    t = now()
    pid = con.execute(
        "INSERT INTO posts(title,body,link,image_url,product_sku,channels,scheduled_at,status,results,created_at,updated_at)"
        " VALUES(?,?,?,?,?,?,?,?,'{}',?,?)",
        (clip(title, 200) or None, clip(body, 5000), link, image, sku, jdump(chs), sched or (t if status == "scheduled" else None),
         status, t, t)).lastrowid
    return get(con, pid)


def get(con, pid: int) -> dict:
    p = _out(one(con, "SELECT * FROM posts WHERE id=?", (pid,)))
    if not p:
        raise Err(404, f"Không có bài đăng {pid}")
    return p


def list_posts(con, status=None, limit=50, offset=0) -> list[dict]:
    if status:
        rows = all_(con, "SELECT * FROM posts WHERE status=? ORDER BY id DESC LIMIT ? OFFSET ?", (status, limit, offset))
    else:
        rows = all_(con, "SELECT * FROM posts ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset))
    return [_out(r) for r in rows]


def update(con, pid: int, data: dict) -> dict:
    p = get(con, pid)
    if p["status"] in ("publishing", "published"):
        raise Err(409, "Bài đã/đang đăng, không sửa được")
    upd = {}
    for k in ("title", "body", "link", "image_url"):
        if k in data:
            upd[k] = data[k]
    if "channels" in data:
        upd["channels"] = jdump(_check_channels(data["channels"]))
    if "scheduled_at" in data:
        upd["scheduled_at"] = norm_ts(data["scheduled_at"])
        upd["status"] = "scheduled" if upd["scheduled_at"] else "draft"
    if upd:
        sets = "".join(f"{k}=?," for k in upd)
        con.execute(f"UPDATE posts SET {sets} updated_at=? WHERE id=?", (*upd.values(), now(), pid))
    return get(con, pid)


def schedule_now(con, pid: int) -> dict:
    p = get(con, pid)
    if p["status"] in ("publishing", "published"):
        raise Err(409, f"Bài đang ở trạng thái {p['status']}")
    con.execute("UPDATE posts SET status='scheduled', scheduled_at=?, updated_at=? WHERE id=?", (now(), now(), pid))
    return get(con, pid)


def delete(con, pid: int) -> None:
    p = get(con, pid)
    if p["status"] == "publishing":
        raise Err(409, "Bài đang đăng")
    con.execute("DELETE FROM posts WHERE id=?", (pid,))


def claim_due(con) -> list[dict]:
    """Atomically move due scheduled posts to 'publishing' and return them."""
    t = now()
    ids = [r["id"] for r in all_(con, "SELECT id FROM posts WHERE status='scheduled' AND scheduled_at<=?", (t,))]
    out = []
    for i in ids:
        if con.execute("UPDATE posts SET status='publishing', updated_at=? WHERE id=? AND status='scheduled'", (t, i)).rowcount:
            out.append(get(con, i))
    return out


def finish(con, pid: int, results: dict) -> dict:
    """results: {channel: {ok, id?, url?, error?}}"""
    p = get(con, pid)
    merged = {**p["results"], **results}
    oks = [merged.get(c, {}).get("ok") for c in p["channels"]]
    status = "published" if all(oks) else ("partial" if any(oks) else "failed")
    con.execute("UPDATE posts SET status=?, results=?, updated_at=? WHERE id=?", (status, jdump(merged), now(), pid))
    return get(con, pid)
