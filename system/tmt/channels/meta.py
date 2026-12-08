"""Facebook Page (Messenger + posts) and Instagram (DM + posts) via Meta Graph API."""
from __future__ import annotations

import hashlib
import hmac

from .base import Channel, ChannelError, http


class Meta(Channel):
    name = "meta"
    label = "Facebook + Instagram"
    caps = {"inbox", "publish"}
    KEYS = ("app_secret", "verify_token", "page_id", "page_access_token", "ig_user_id", "graph_version")
    REQUIRED = ("app_secret", "verify_token", "page_id", "page_access_token")
    SECRET_KEYS = ("app_secret", "page_access_token", "verify_token")
    note = ("Cần Meta app (Messenger + Instagram), Page access token dài hạn, quyền pages_messaging, "
            "pages_manage_posts, instagram_basic, instagram_manage_messages, instagram_content_publish. "
            "Webhook: https://tmt-craft.com/webhooks/meta")

    @property
    def base(self) -> str:
        return f"https://graph.facebook.com/{self.cfg.get('graph_version') or 'v21.0'}"

    def verify_signature(self, body: bytes, header: str | None) -> bool:
        secret = self.cfg.get("app_secret")
        if not secret or not header or not header.startswith("sha256="):
            return False
        exp = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(exp, header[7:])

    @staticmethod
    def parse(payload: dict) -> list[dict]:
        """Webhook payload → inbound messages [{channel, thread_id, sender_id, text, external_id, at, attachments}]."""
        out = []
        obj = payload.get("object")
        channel = "instagram" if obj == "instagram" else "facebook"
        for entry in payload.get("entry") or []:
            for ev in entry.get("messaging") or []:
                msg = ev.get("message") or {}
                if not msg or msg.get("is_echo"):
                    continue
                sender = (ev.get("sender") or {}).get("id")
                atts = [{"type": a.get("type"), "url": (a.get("payload") or {}).get("url")} for a in msg.get("attachments") or []]
                text = msg.get("text") or ("[" + ", ".join(a["type"] or "file" for a in atts) + "]" if atts else "")
                if not sender or not text:
                    continue
                ts_ms = ev.get("timestamp")
                at = None
                if ts_ms:
                    import datetime as dt
                    at = dt.datetime.fromtimestamp(ts_ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                out.append({"channel": channel, "thread_id": sender, "sender_id": sender, "text": text,
                            "external_id": msg.get("mid"), "at": at, "attachments": atts or None})
        return out

    def profile_name(self, user_id: str) -> str | None:
        try:
            with http(8) as c:
                r = c.get(f"{self.base}/{user_id}", params={"fields": "name", "access_token": self.cfg["page_access_token"]})
            return r.json().get("name") if r.status_code == 200 else None
        except Exception:
            return None

    def send_text(self, recipient_id: str, text: str) -> dict:
        self.need()
        with http() as c:
            r = c.post(f"{self.base}/me/messages", params={"access_token": self.cfg["page_access_token"]},
                       json={"recipient": {"id": recipient_id}, "messaging_type": "RESPONSE", "message": {"text": text[:2000]}})
        self.raise_for(r, "Gửi tin Meta lỗi")
        return {"id": r.json().get("message_id")}

    def check(self) -> dict:
        self.need()
        with http() as c:
            r = c.get(f"{self.base}/{self.cfg['page_id']}", params={"fields": "name", "access_token": self.cfg["page_access_token"]})
        self.raise_for(r, "Kiểm tra Page lỗi")
        return {"ok": True, "page": r.json().get("name")}


class Facebook(Meta):
    name = "facebook"
    label = "Facebook Page"

    def publish(self, post: dict) -> dict:
        self.need()
        tok, page = self.cfg["page_access_token"], self.cfg["page_id"]
        msg = post["body"] + (f"\n\n{post['link']}" if post.get("link") and post.get("image_url") else "")
        with http(60) as c:
            if post.get("image_url"):
                r = c.post(f"{self.base}/{page}/photos", data={"url": post["image_url"], "caption": msg, "access_token": tok})
            else:
                data = {"message": msg, "access_token": tok}
                if post.get("link"):
                    data["link"] = post["link"]
                r = c.post(f"{self.base}/{page}/feed", data=data)
        self.raise_for(r, "Đăng Facebook lỗi")
        j = r.json()
        pid = j.get("post_id") or j.get("id")
        return {"id": pid, "url": f"https://www.facebook.com/{pid}"}


class Instagram(Meta):
    name = "instagram"
    label = "Instagram"
    REQUIRED = Meta.REQUIRED + ("ig_user_id",)

    def publish(self, post: dict) -> dict:
        self.need()
        if not post.get("image_url"):
            raise ChannelError("Instagram cần ảnh")
        tok, ig = self.cfg["page_access_token"], self.cfg["ig_user_id"]
        cap = post["body"] + (f"\n\n{post['link']}" if post.get("link") else "")
        with http(90) as c:
            r = c.post(f"{self.base}/{ig}/media", data={"image_url": post["image_url"], "caption": cap[:2200], "access_token": tok})
            self.raise_for(r, "Tạo media Instagram lỗi")
            r2 = c.post(f"{self.base}/{ig}/media_publish", data={"creation_id": r.json()["id"], "access_token": tok})
            self.raise_for(r2, "Đăng Instagram lỗi")
            mid = r2.json()["id"]
            r3 = c.get(f"{self.base}/{mid}", params={"fields": "permalink", "access_token": tok})
        return {"id": mid, "url": r3.json().get("permalink") if r3.status_code == 200 else None}
