import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from tmt import channels
from tmt.api import create_app
from tmt.channels import base
from tmt.config import Config
from tmt.db import connect
from tmt.services import auth

DATA_JS = Path(__file__).resolve().parents[2] / "js" / "data.js"


class FakeNet:
    """Records outgoing channel HTTP calls and answers from a route table."""

    def __init__(self):
        self.calls, self.routes = [], []

    def on(self, method, contains, status=200, body=None):
        self.routes.insert(0, (method, contains, status, body if body is not None else {}))

    def __call__(self, req: httpx.Request):
        self.calls.append(req)
        for m, c, s, b in self.routes:
            if req.method == m and c in str(req.url):
                return httpx.Response(s, json=b(req) if callable(b) else b)
        return httpx.Response(404, json={"error": "no fake route", "url": str(req.url)})


@pytest.fixture
def net(monkeypatch):
    n = FakeNet()
    monkeypatch.setattr(base, "transport", httpx.MockTransport(n))
    return n


@pytest.fixture
def env(tmp_path, monkeypatch):
    for k in list(__import__("os").environ):
        if k.startswith("TMT_"):
            monkeypatch.delenv(k)
    cfg = Config(db_path=str(tmp_path / "t.db"), jobs=False, trust_proxy=False,
                 public_origins=["https://tmt-craft.com"])
    app = create_app(cfg)
    con = connect(cfg.db_path)
    auth.create_user(con, "admin", "correct-horse-1")
    tok = auth.issue(con, 1, "test", "api")["token"]
    client = TestClient(app)
    client.headers["Authorization"] = f"Bearer {tok}"
    if DATA_JS.exists():
        r = client.post("/api/products/import", json={"data_js": DATA_JS.read_text(encoding="utf-8")})
        assert r.status_code == 200, r.text
    yield type("Env", (), {"app": app, "cfg": cfg, "con": con, "c": client, "token": tok})
    con.close()


def first_sku(env):
    return env.c.get("/api/products").json()[0]
