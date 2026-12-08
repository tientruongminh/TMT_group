"""Users (admin UI login) and bearer tokens (sessions for the UI, long-lived API tokens for CLI/MCP)."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import secrets

from ..db import all_, one, tx
from ..util import Err, now, ts

ITER = 240_000


def hash_pw(pw: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), ITER).hex()
    return f"pbkdf2_sha256${ITER}${salt}${h}"


def check_pw(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
    except ValueError:
        return False
    got = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it)).hex()
    return hmac.compare_digest(got, h)


def _th(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(con, username: str, password: str) -> int:
    if len(password) < 10:
        raise Err(400, "Mật khẩu cần ít nhất 10 ký tự")
    with tx(con):
        r = one(con, "SELECT id FROM users WHERE username=?", (username,))
        if r:
            con.execute("UPDATE users SET pw_hash=? WHERE id=?", (hash_pw(password), r["id"]))
            con.execute("DELETE FROM tokens WHERE user_id=? AND kind='session'", (r["id"],))
            return r["id"]
        return con.execute("INSERT INTO users(username,pw_hash,created_at) VALUES(?,?,?)",
                           (username, hash_pw(password), now())).lastrowid


def issue(con, user_id: int | None, name: str, kind: str, hours: int | None = None) -> dict:
    token = ("tmt_" if kind == "api" else "tms_") + secrets.token_urlsafe(32)
    exp = ts(dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)) if hours else None
    tid = con.execute(
        "INSERT INTO tokens(user_id,name,kind,hash,prefix,created_at,expires_at) VALUES(?,?,?,?,?,?,?)",
        (user_id, name, kind, _th(token), token[:8], now(), exp)).lastrowid
    return {"id": tid, "token": token, "name": name, "kind": kind, "expires_at": exp}


def login(con, username: str, password: str, hours: int) -> dict:
    u = one(con, "SELECT * FROM users WHERE username=?", (username,))
    if not u or not check_pw(password, u["pw_hash"]):
        raise Err(401, "Sai tên đăng nhập hoặc mật khẩu")
    con.execute("DELETE FROM tokens WHERE kind='session' AND expires_at < ?", (now(),))
    return {**issue(con, u["id"], f"session:{username}", "session", hours), "username": username}


def verify(con, token: str) -> dict:
    t = one(con, "SELECT t.*, u.username FROM tokens t LEFT JOIN users u ON u.id=t.user_id WHERE t.hash=?",
            (_th(token),))
    if not t or (t["expires_at"] and t["expires_at"] < now()):
        raise Err(401, "Token không hợp lệ hoặc đã hết hạn")
    if not t["last_used_at"] or t["last_used_at"][:15] != now()[:15]:  # write at most every ~10 min
        con.execute("UPDATE tokens SET last_used_at=? WHERE id=?", (now(), t["id"]))
    return {"token_id": t["id"], "user": {"id": t["user_id"], "username": t["username"] or t["name"]}, "kind": t["kind"]}


def list_tokens(con) -> list[dict]:
    return all_(con, "SELECT id,name,kind,prefix,created_at,expires_at,last_used_at FROM tokens "
                     "WHERE kind='api' ORDER BY id")


def revoke(con, token_id: int) -> None:
    if not con.execute("DELETE FROM tokens WHERE id=?", (token_id,)).rowcount:
        raise Err(404, "Không có token này")
