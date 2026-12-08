from __future__ import annotations

from ..db import one
from ..util import jdump, jload, now

DEFAULT_SHOP = {"name": "TMT Craft", "ship_fee": 30000, "free_ship_from": 300000}


def get(con, key: str, default=None):
    r = one(con, "SELECT value FROM settings WHERE key=?", (key,))
    return jload(r["value"], default) if r else default


def put(con, key: str, value) -> None:
    con.execute(
        "INSERT INTO settings(key,value,updated_at) VALUES(?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, jdump(value), now()))


def shop(con) -> dict:
    return {**DEFAULT_SHOP, **(get(con, "shop", {}) or {})}
