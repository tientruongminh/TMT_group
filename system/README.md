# TMT Craft CRM

CRM + unified inbox + multi-channel orders/posting for tmt-craft.com, usable from a web admin, a CLI (`tmt`) and an MCP server (`tmt-mcp`) for AI assistants.

```
website checkout ─┐                          ┌─ admin UI  /admin
Messenger / IG ───┤ webhooks                 ├─ CLI       tmt
Zalo OA ──────────┼──────────► FastAPI ◄─────┼─ MCP       tmt-mcp
TikTok / Shopee ──┘ sync        SQLite       └─ jobs: scheduled posts, marketplace sync, token refresh
```

## Server (crawl)
- Code: `/opt/tmtcraft-crm` (venv inside), service `tmtcraft-crm` on 127.0.0.1:8090, nginx proxies `/api`, `/webhooks`, `/admin`.
- Data: `/var/lib/tmtcraft/tmt.db` (user `tmtcrm`). Env: `/etc/tmtcraft/crm.env`.
- Deploy: `rsync -a --delete --exclude .venv --exclude '*.db*' ./ crawl:/opt/tmtcraft-crm/ && ssh crawl 'cd /opt/tmtcraft-crm && .venv/bin/pip install -q . && systemctl restart tmtcraft-crm'`
- Admin: `tmt-server user <name>` · `tmt-server token <name>` · `tmt-server import-products /var/www/tmtcraft/js/data.js`
  (run as `tmtcrm` with `TMT_DB` set from the env file).

## CLI
```
tmt login --url https://tmt-craft.com            # or --token tmt_…
tmt stats
tmt orders list --status new,confirmed
tmt orders create --name "Lan" --phone 0912345678 --address "…" --item <sku>:2:Đỏ:LAN
tmt orders status TMT-261208-K4QZ printing
tmt inbox list --unread ; tmt inbox reply 12 "Dạ shop còn hàng ạ"
tmt posts create --channels facebook,instagram --product <sku> --at 2026-12-12T20:00
tmt channels set meta page_id=… page_access_token=… app_secret=… verify_token=…
tmt --json …                                       # machine-readable output
```

## MCP
`claude mcp add --scope user tmt-craft -- /path/to/.venv/bin/tmt-mcp` — uses the CLI login (`~/.config/tmt-craft/cli.json`) or `TMT_URL`/`TMT_TOKEN`.

## Channels — what each needs
| Channel | Keys (`tmt channels set <name> k=v …`) | Webhook |
|---|---|---|
| meta (Facebook Page + Instagram) | app_secret, verify_token, page_id, page_access_token, ig_user_id | `https://tmt-craft.com/webhooks/meta` (fields: messages) |
| zalo (OA) | app_id, app_secret, access_token, refresh_token, oa_secret_key | `https://tmt-craft.com/webhooks/zalo` |
| pinterest | access_token, board_id (+ app_id, app_secret, refresh_token for auto-refresh) | — |
| tiktok (Shop) | app_key, app_secret, access_token, shop_cipher | `https://tmt-craft.com/webhooks/tiktok` |
| shopee | partner_id, partner_key, shop_id, access_token | `https://tmt-craft.com/webhooks/shopee` |

Secrets are stored in the server DB and never returned by the API (masked). Never commit them.
TikTok Shop and Shopee signing follows their public docs but has not been run against a real shop yet.

## Dev
`uv sync --extra dev && uv pip install -e . && .venv/bin/python -m pytest -q`
