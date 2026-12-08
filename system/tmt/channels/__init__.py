"""Channel adapters. Each one: name, label, caps, KEYS, SECRET_KEYS; configured()/missing(); optional
send_text, publish, fetch_orders, refresh, check. Config = env TMT_<NAME>_<KEY> overlaid by DB setting channel:<name>."""
from __future__ import annotations

from .base import Channel, ChannelError, cfg_for, save_cfg
from .meta import Facebook, Instagram, Meta
from .pinterest import Pinterest
from .shopee import Shopee
from .tiktok import TikTokShop
from .web import Web
from .zalo import Zalo

ADAPTERS: dict[str, type[Channel]] = {c.name: c for c in (Web, Meta, Facebook, Instagram, Zalo, Pinterest, TikTokShop, Shopee)}
# Settings live per provider: facebook/instagram share the "meta" config.
CONFIG_OWNER = {"facebook": "meta", "instagram": "meta", "messenger": "meta"}


def get(con, name: str) -> Channel:
    if name == "messenger":
        name = "facebook"
    cls = ADAPTERS.get(name)
    if not cls:
        raise ChannelError(f"Không có kênh {name!r}")
    return cls(cfg_for(con, CONFIG_OWNER.get(name, name), cls.KEYS))


def status(con) -> list[dict]:
    out = []
    for name in ("web", "meta", "zalo", "pinterest", "tiktok", "shopee"):
        ch = get(con, name)
        out.append({"name": name, "label": ch.label, "caps": sorted(ch.caps), "configured": ch.configured(),
                    "missing": ch.missing(), "config": ch.public_config(), "note": ch.note})
    return out


__all__ = ["ADAPTERS", "Channel", "ChannelError", "get", "status", "save_cfg", "cfg_for"]
