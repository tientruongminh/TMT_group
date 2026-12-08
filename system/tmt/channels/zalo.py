"""Zalo Official Account: inbound via webhook, reply via OA Open API v3 (customer-service message)."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac

from ..util import now, parse_ts, ts
from .base import Channel, ChannelError, http

API = "https://openapi.zalo.me"
OAUTH = "https://oauth.zaloapp.com/v4/oa/access_token"


class Zalo(Channel):
    name = "zalo"
    label = "Zalo OA"
    caps = {"inbox"}
    KEYS = ("app_id", "app_secret", "oa_secret_key", "access_token", "refresh_token", "expires_at")
    REQUIRED = ("app_id", "app_secret", "access_token")
    SECRET_KEYS = ("app_secret", "oa_secret_key", "access_token", "refresh_token")
    note = ("Cần Zalo OA đã xác thực + app trên developers.zalo.me (quyền gửi tin tư vấn). Access token sống ~25h, "
            "hệ thống tự refresh bằng refresh_token. Webhook: https://tmt-craft.com/webhooks/zalo. "
            "Chỉ trả lời được trong 7 ngày kể từ tin cuối của khách (quy định Zalo).")

    def verify_signature(self, raw: bytes, body: dict, header: str | None) -> bool:
        """X-ZEvent-Signature: mac=sha256(appId + rawBody + timeStamp + OAsecretKey)."""
        key = self.cfg.get("oa_secret_key")
        if not key:
            return True  # not configured → accept (documented); set oa_secret_key to enforce
        if not header:
            return False
        raw = f"{body.get('app_id', '')}{raw.decode('utf-8', 'replace')}{body.get('timestamp', '')}{key}"
        exp = hashlib.sha256(raw.encode()).hexdigest()
        return hmac.compare_digest("mac=" + exp, header) or hmac.compare_digest(exp, header)

    @staticmethod
    def parse(payload: dict) -> list[dict]:
        ev = payload.get("event_name") or ""
        if not ev.startswith("user_send_"):
            return []
        sender = (payload.get("sender") or {}).get("id")
        msg = payload.get("message") or {}
        text = msg.get("text") or f"[{ev.replace('user_send_', '')}]"
        atts = [{"type": a.get("type"), "url": (a.get("payload") or {}).get("url")} for a in msg.get("attachments") or []]
        at = None
        if payload.get("timestamp"):
            at = dt.datetime.fromtimestamp(int(payload["timestamp"]) / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if not sender:
            return []
        return [{"channel": "zalo", "thread_id": sender, "sender_id": sender, "text": text,
                 "external_id": msg.get("msg_id"), "at": at, "attachments": atts or None}]

    def send_text(self, recipient_id: str, text: str) -> dict:
        self.need()
        with http() as c:
            r = c.post(f"{API}/v3.0/oa/message/cs", headers={"access_token": self.cfg["access_token"]},
                       json={"recipient": {"user_id": recipient_id}, "message": {"text": text[:2000]}})
        self.raise_for(r, "Gửi Zalo lỗi")
        j = r.json()
        if j.get("error"):
            raise ChannelError(f"Gửi Zalo lỗi: {j.get('error')} {j.get('message')}")
        return {"id": (j.get("data") or {}).get("message_id")}

    def needs_refresh(self) -> bool:
        exp = self.cfg.get("expires_at")
        if not self.cfg.get("refresh_token"):
            return False
        if not exp:
            return True
        return parse_ts(exp) < dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)

    def refresh(self) -> dict:
        """Returns new {access_token, refresh_token, expires_at} to store."""
        with http() as c:
            r = c.post(OAUTH, headers={"secret_key": self.cfg["app_secret"]},
                       data={"refresh_token": self.cfg["refresh_token"], "app_id": self.cfg["app_id"], "grant_type": "refresh_token"})
        self.raise_for(r, "Refresh Zalo token lỗi")
        j = r.json()
        if "access_token" not in j:
            raise ChannelError(f"Refresh Zalo token lỗi: {j}")
        exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=int(j.get("expires_in", 90000)))
        return {"access_token": j["access_token"], "refresh_token": j.get("refresh_token") or self.cfg["refresh_token"],
                "expires_at": ts(exp)}

    def check(self) -> dict:
        self.need()
        with http() as c:
            r = c.get(f"{API}/v2.0/oa/getoa", headers={"access_token": self.cfg["access_token"]})
        self.raise_for(r, "Kiểm tra Zalo OA lỗi")
        j = r.json()
        if j.get("error"):
            raise ChannelError(f"Zalo: {j.get('message')}")
        return {"ok": True, "oa": (j.get("data") or {}).get("name"), "checked_at": now()}
