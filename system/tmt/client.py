"""Thin HTTP client used by the CLI and the MCP server."""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

CONF = Path(os.environ.get("TMT_CLI_CONFIG", Path.home() / ".config" / "tmt-craft" / "cli.json"))


class ApiError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(f"[{status}] {msg}")
        self.status, self.msg = status, msg


def load_conf() -> dict:
    c = {}
    if CONF.exists():
        c = json.loads(CONF.read_text())
    if os.environ.get("TMT_URL"):
        c["url"] = os.environ["TMT_URL"]
    if os.environ.get("TMT_TOKEN"):
        c["token"] = os.environ["TMT_TOKEN"]
    c.setdefault("url", "https://tmt-craft.com")
    return c


def save_conf(c: dict) -> None:
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps(c, indent=2))
    CONF.chmod(0o600)


class Client:
    def __init__(self, url: str | None = None, token: str | None = None, transport=None):
        c = load_conf()
        self.url = (url or c["url"]).rstrip("/")
        self.token = token or c.get("token")
        self.http = httpx.Client(base_url=self.url, timeout=90, transport=transport,
                                 headers={"Authorization": f"Bearer {self.token}"} if self.token else {})

    def req(self, method: str, path: str, params: dict | None = None, json_body=None):
        params = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            r = self.http.request(method, path, params=params, json=json_body)
        except httpx.HTTPError as e:
            raise ApiError(0, f"Không kết nối được {self.url}: {e}")
        try:
            data = r.json()
        except ValueError:
            data = {"error": r.text[:300]}
        if r.status_code >= 400:
            msg = data.get("error") or data.get("detail") if isinstance(data, dict) else data
            raise ApiError(r.status_code, msg if isinstance(msg, str) else json.dumps(msg, ensure_ascii=False))
        return data

    def get(self, path, **params):
        return self.req("GET", path, params)

    def post(self, path, body=None, **params):
        return self.req("POST", path, params, body if body is not None else {})

    def patch(self, path, body):
        return self.req("PATCH", path, None, body)

    def put(self, path, body):
        return self.req("PUT", path, None, body)

    def delete(self, path):
        return self.req("DELETE", path)
