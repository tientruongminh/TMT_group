"""`tmt-server` — server-side admin: init DB, users, tokens, run the API."""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from .config import Config
from .db import connect, migrate
from .services import auth, catalog


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tmt-server")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init", help="tạo/migrate database")
    p = sp.add_parser("user", help="tạo user hoặc đặt lại mật khẩu"); p.add_argument("username")
    p.add_argument("--password-env", help="đọc mật khẩu từ biến môi trường này thay vì hỏi")
    p = sp.add_parser("token", help="tạo API token cho CLI/MCP"); p.add_argument("name")
    p = sp.add_parser("import-products", help="nhập js/data.js"); p.add_argument("file")
    p = sp.add_parser("run"); p.add_argument("--host", default="127.0.0.1"); p.add_argument("--port", type=int, default=8090)
    a = ap.parse_args(argv)
    cfg = Config()
    if a.cmd == "run":
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(cfg), host=a.host, port=a.port, proxy_headers=True, forwarded_allow_ips="127.0.0.1")
        return
    con = connect(cfg.db_path)
    v = migrate(con)
    if cfg.db_path != ":memory:" and Path(cfg.db_path).exists():
        os.chmod(cfg.db_path, 0o600)
    if a.cmd == "init":
        print(f"DB {cfg.db_path} ở schema v{v}")
    elif a.cmd == "user":
        pw = os.environ.get(a.password_env, "") if a.password_env else getpass.getpass("Mật khẩu (≥10 ký tự): ")
        uid = auth.create_user(con, a.username, pw)
        print(f"User {a.username} (#{uid}) sẵn sàng")
    elif a.cmd == "token":
        t = auth.issue(con, None, a.name, "api")
        print(t["token"])
        print(f"(token #{t['id']} '{a.name}' — chỉ hiện một lần)", file=sys.stderr)
    elif a.cmd == "import-products":
        r = catalog.import_catalog(con, catalog.parse_data_js(Path(a.file).read_text(encoding="utf-8")), cfg.site_url)
        print(r)


if __name__ == "__main__":
    main()
