from __future__ import annotations

import httpx

from ..config import env
from ..services import settings

# Tests swap this for an httpx.MockTransport.
transport: httpx.BaseTransport | None = None


class ChannelError(Exception):
    pass


def http(timeout: float = 20) -> httpx.Client:
    return httpx.Client(timeout=timeout, transport=transport, headers={"User-Agent": "tmt-craft-crm/0.1"})


def cfg_for(con, owner: str, keys: tuple[str, ...]) -> dict:
    cfg = {k: env(f"TMT_{owner.upper()}_{k.upper()}") or None for k in keys}
    stored = settings.get(con, f"channel:{owner}", {}) or {}
    cfg.update({k: v for k, v in stored.items() if v not in (None, "")})
    return cfg


def save_cfg(con, owner: str, values: dict, allowed: tuple[str, ...]) -> dict:
    bad = [k for k in values if k not in allowed]
    if bad:
        raise ChannelError(f"Khóa không hợp lệ cho {owner}: {', '.join(bad)}. Hợp lệ: {', '.join(allowed)}")
    cur = settings.get(con, f"channel:{owner}", {}) or {}
    for k, v in values.items():
        if v in (None, ""):
            cur.pop(k, None)
        else:
            cur[k] = v
    settings.put(con, f"channel:{owner}", cur)
    return cur


class Channel:
    name = ""
    label = ""
    caps: set[str] = set()
    KEYS: tuple[str, ...] = ()
    REQUIRED: tuple[str, ...] = ()
    SECRET_KEYS: tuple[str, ...] = ()
    note = ""

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def missing(self) -> list[str]:
        return [k for k in self.REQUIRED if not self.cfg.get(k)]

    def configured(self) -> bool:
        return not self.missing()

    def public_config(self) -> dict:
        """Config with secrets masked — safe to show in UI/CLI/MCP."""
        out = {}
        for k in self.KEYS:
            v = self.cfg.get(k)
            if v and k in self.SECRET_KEYS:
                out[k] = "••••" + str(v)[-4:]
            else:
                out[k] = v
        return out

    def need(self):
        m = self.missing()
        if m:
            raise ChannelError(f"Kênh {self.label} chưa cấu hình: thiếu {', '.join(m)}")

    # Capabilities — subclasses override what they support.
    def send_text(self, recipient_id: str, text: str) -> dict:
        raise ChannelError(f"{self.label} không hỗ trợ gửi tin")

    def publish(self, post: dict) -> dict:
        raise ChannelError(f"{self.label} không hỗ trợ đăng bài")

    def fetch_orders(self, since: int) -> list[dict]:
        raise ChannelError(f"{self.label} không hỗ trợ đồng bộ đơn")

    def check(self) -> dict:
        self.need()
        return {"ok": True}

    @staticmethod
    def raise_for(r: httpx.Response, what: str):
        if r.status_code >= 400:
            try:
                j = r.json()
            except ValueError:
                j = r.text[:300]
            raise ChannelError(f"{what}: HTTP {r.status_code} {j}")
