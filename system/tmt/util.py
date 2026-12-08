"""Small helpers shared by every layer."""
from __future__ import annotations

import datetime as dt
import json
import re
import secrets
import unicodedata

TS = "%Y-%m-%dT%H:%M:%SZ"


class Err(Exception):
    """A user-facing error. The API turns it into {"error": msg} with this status."""

    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status, self.msg = status, msg


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime(TS)


def parse_ts(s: str | None) -> dt.datetime | None:
    """Accept '2026-12-08', '2026-12-08T10:00', '...Z' or '+07:00'. Naive times are Vietnam time."""
    if not s:
        return None
    s = s.strip().replace(" ", "T")
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        t = dt.datetime.fromisoformat(s)
    except ValueError:
        raise Err(400, f"Thời gian không hợp lệ: {s!r} (dùng dạng 2026-12-08T09:00 hoặc ...+07:00)")
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone(dt.timedelta(hours=7)))
    return t.astimezone(dt.timezone.utc)


def ts(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime(TS)


def norm_ts(s: str | None) -> str | None:
    t = parse_ts(s)
    return ts(t) if t else None


def jdump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def jload(s, default=None):
    if s in (None, ""):
        return default
    try:
        return json.loads(s)
    except (TypeError, ValueError):
        return default


def fold(s: str | None) -> str:
    """Lowercase, strip Vietnamese accents: 'Đồ Chơi' -> 'do choi'."""
    s = (s or "").lower().replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm_phone(p: str | None) -> str | None:
    """Vietnamese numbers become 0xxxxxxxxx; foreign numbers keep a leading +. None if not a phone."""
    if not p:
        return None
    raw = str(p).strip()
    d = re.sub(r"\D", "", raw)
    if len(d) < 8 or len(d) > 15:
        return None
    if d.startswith("84") and len(d) == 11:
        return "0" + d[2:]
    if raw.startswith("+") and not d.startswith("84"):
        return "+" + d
    return d


def code(prefix: str) -> str:
    """Human-friendly id like TMT-261208-K4QZ (date in Vietnam time)."""
    vn = dt.datetime.now(dt.timezone(dt.timedelta(hours=7)))
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return f"{prefix}-{vn:%y%m%d}-" + "".join(secrets.choice(alphabet) for _ in range(4))


def clip(s, n: int) -> str:
    s = "" if s is None else str(s).strip()
    return s[:n]
