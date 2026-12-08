"""Work that touches external channels: replies, publishing, marketplace sync, token refresh.
Called by the API (on demand) and by the background loop."""
from __future__ import annotations

import asyncio
import logging
import time

from . import channels
from .channels import ChannelError
from .db import connect
from .services import inbox, orders, posts, settings

log = logging.getLogger("tmt.jobs")


def send_reply(con, cv_id: int, text: str, author: str | None) -> dict:
    v = inbox.get_conversation(con, cv_id, 1, mark_read=False)
    msg = inbox.add_outbound(con, cv_id, text, author)
    if v["channel"] == "web":
        return inbox.mark_sent(con, msg["id"], False, error="Khách website không có kênh chat — hãy gọi/Zalo/email cho khách. "
                                                            "Tin này được lưu làm ghi chú.")
    try:
        res = channels.get(con, v["channel"]).send_text(v["recipient_id"], text)
        return inbox.mark_sent(con, msg["id"], True, external_id=res.get("id"))
    except (ChannelError, Exception) as e:  # network errors too
        return inbox.mark_sent(con, msg["id"], False, error=str(e))


def publish(con, post: dict) -> dict:
    results = {}
    for ch in post["channels"]:
        if post["results"].get(ch, {}).get("ok"):
            continue  # already published there (retry of a partial)
        try:
            results[ch] = {"ok": True, **channels.get(con, ch).publish(post)}
        except Exception as e:
            results[ch] = {"ok": False, "error": str(e)[:500]}
    return posts.finish(con, post["id"], results)


def publish_now(con, pid: int) -> dict:
    p = posts.get(con, pid)
    if p["status"] == "publishing":
        raise ChannelError("Bài đang được đăng")
    con.execute("UPDATE posts SET status='publishing' WHERE id=?", (pid,))
    return publish(con, posts.get(con, pid))


def publish_due(con) -> list[dict]:
    return [publish(con, p) for p in posts.claim_due(con)]


def sync_marketplaces(con, only: str | None = None) -> dict:
    report = {}
    for name in ("tiktok", "shopee"):
        if only and name != only:
            continue
        ch = channels.get(con, name)
        if not ch.configured():
            report[name] = {"skipped": "chưa cấu hình"}
            continue
        key = f"sync:{name}"
        since = int(settings.get(con, key, 0) or 0) or int(time.time()) - 7 * 86400
        started = int(time.time())
        try:
            created = updated = 0
            for ext in ch.fetch_orders(since - 600):
                _, new = orders.import_external(con, name, ext)
                created += new
                updated += not new
            settings.put(con, key, started)
            report[name] = {"created": created, "seen": created + updated}
        except Exception as e:
            report[name] = {"error": str(e)[:500]}
    return report


def refresh_tokens(con) -> dict:
    out = {}
    for name in ("zalo", "pinterest"):
        ch = channels.get(con, name)
        if hasattr(ch, "needs_refresh") and ch.needs_refresh():
            try:
                channels.save_cfg(con, name, ch.refresh(), ch.KEYS)
                out[name] = "refreshed"
            except Exception as e:
                out[name] = f"error: {e}"[:300]
    return out


async def loop(db_path: str):
    """Background scheduler started by the API when TMT_JOBS=1."""
    tick = 0
    while True:
        try:
            def work(t=tick):
                con = connect(db_path)
                try:
                    publish_due(con)
                    if t % 20 == 0:
                        sync_marketplaces(con)
                    if t % 60 == 0:
                        refresh_tokens(con)
                finally:
                    con.close()
            await asyncio.to_thread(work)
        except Exception:
            log.exception("job loop")
        tick += 1
        await asyncio.sleep(30)
