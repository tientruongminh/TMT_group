import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from tmt import cli, client, mcp_server


@pytest.fixture
def wired(env, monkeypatch, tmp_path):
    monkeypatch.setattr(client, "CONF", tmp_path / "cli.json")
    monkeypatch.setenv("TMT_URL", "http://testserver")
    monkeypatch.setenv("TMT_TOKEN", env.token)
    orig = client.Client.__init__

    def init(self, url=None, token=None, transport=None):
        orig(self, url, token)
        self.http = TestClient(env.app, headers={"Authorization": f"Bearer {self.token}"} if self.token else {})
    monkeypatch.setattr(client.Client, "__init__", init)
    monkeypatch.setattr(mcp_server, "_cl", None)
    return env


def test_cli_flow(wired, capsys):
    sku = wired.c.get("/api/products").json()[0]["sku"]
    cli.main(["orders", "create", "--name", "Tú", "--phone", "0966666666", "--address", "HN", "--item", f"{sku}:2:Đỏ:TU"])
    out = capsys.readouterr().out
    assert "Đã tạo TMT-" in out
    code = out.split()[2]
    cli.main(["orders", "status", code, "confirmed"])
    cli.main(["--json", "orders", "show", code])
    o = json.loads(capsys.readouterr().out.split("\n", 1)[1])
    assert o["status"] == "confirmed" and o["items"][0]["personalization"] == "TU"
    cli.main(["customers", "list", "tú"])
    assert "0966666666" in capsys.readouterr().out
    cli.main(["channels", "status"])
    assert "zalo" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        cli.main(["orders", "status", code, "delivered"])
    assert "Không thể chuyển" in str(e.value)


def test_mcp_tools(wired):
    tools = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"search_customers", "create_order", "reply_conversation", "create_post", "get_stats"} <= tools
    sku = wired.c.get("/api/products").json()[0]["sku"]
    o = mcp_server.create_order(items=[{"sku": sku, "qty": 1}], customer_name="Mai", phone="0944444444", address="ĐN")
    assert o["code"].startswith("TMT-")
    assert mcp_server.update_order_status(o["code"], "printing")["status"] == 409
    assert mcp_server.search_customers("mai")[0]["phone"] == "0944444444"
    assert mcp_server.get_stats()["orders"] == 1
