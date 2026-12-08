"""Pinterest: publish pins to a board via API v5."""
from __future__ import annotations

import base64
import datetime as dt

from ..util import ts
from .base import Channel, ChannelError, http

API = "https://api.pinterest.com/v5"


class Pinterest(Channel):
    name = "pinterest"
    label = "Pinterest"
    caps = {"publish"}
    KEYS = ("access_token", "board_id", "app_id", "app_secret", "refresh_token", "expires_at")
    REQUIRED = ("access_token", "board_id")
    SECRET_KEYS = ("access_token", "app_secret", "refresh_token")
    note = "Cần app Pinterest được duyệt (Standard/Trial) với quyền pins:write, boards:read."

    def _h(self):
        return {"Authorization": f"Bearer {self.cfg['access_token']}"}

    def publish(self, post: dict) -> dict:
        self.need()
        if not post.get("image_url"):
            raise ChannelError("Pinterest cần ảnh")
        body = {"board_id": self.cfg["board_id"], "title": (post.get("title") or "")[:100],
                "description": post["body"][:500], "media_source": {"source_type": "image_url", "url": post["image_url"]}}
        if post.get("link"):
            body["link"] = post["link"]
        with http(60) as c:
            r = c.post(f"{API}/pins", headers=self._h(), json=body)
        self.raise_for(r, "Đăng Pinterest lỗi")
        pid = r.json()["id"]
        return {"id": pid, "url": f"https://www.pinterest.com/pin/{pid}/"}

    def boards(self) -> list[dict]:
        with http() as c:
            r = c.get(f"{API}/boards", headers=self._h(), params={"page_size": 100})
        self.raise_for(r, "Lấy board Pinterest lỗi")
        return [{"id": b["id"], "name": b["name"]} for b in r.json().get("items", [])]

    def check(self) -> dict:
        if not self.cfg.get("access_token"):
            self.need()
        with http() as c:
            r = c.get(f"{API}/user_account", headers=self._h())
        self.raise_for(r, "Kiểm tra Pinterest lỗi")
        return {"ok": True, "user": r.json().get("username"), "boards": self.boards()}

    def needs_refresh(self) -> bool:
        if not (self.cfg.get("refresh_token") and self.cfg.get("app_id") and self.cfg.get("app_secret")):
            return False
        exp = self.cfg.get("expires_at")
        if not exp:
            return False
        from ..util import parse_ts
        return parse_ts(exp) < dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)

    def refresh(self) -> dict:
        basic = base64.b64encode(f"{self.cfg['app_id']}:{self.cfg['app_secret']}".encode()).decode()
        with http() as c:
            r = c.post(f"{API}/oauth/token", headers={"Authorization": f"Basic {basic}"},
                       data={"grant_type": "refresh_token", "refresh_token": self.cfg["refresh_token"]})
        self.raise_for(r, "Refresh Pinterest token lỗi")
        j = r.json()
        out = {"access_token": j["access_token"],
               "expires_at": ts(dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=int(j.get("expires_in", 2592000))))}
        if j.get("refresh_token"):
            out["refresh_token"] = j["refresh_token"]
        return out
