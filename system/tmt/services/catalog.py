"""Products. The storefront's js/data.js stays the source for the website; `import_catalog` syncs it here."""
from __future__ import annotations

import json
import re

from ..db import all_, one, tx
from ..util import Err, clip, fold, now
from . import settings

FIELDS = ("name", "name_en", "category", "price", "cost", "image", "description", "personalizable", "active")


def _search(p: dict) -> str:
    return fold(" ".join(str(p.get(k) or "") for k in ("sku", "name", "name_en", "category")))


def list_products(con, q=None, category=None, active: bool | None = True, limit=200, offset=0) -> list[dict]:
    where, args = [], []
    if q:
        where.append("search LIKE ?"); args.append(f"%{fold(q)}%")
    if category:
        where.append("category=?"); args.append(category)
    if active is not None:
        where.append("active=?"); args.append(int(active))
    sql = ("SELECT id,sku,name,name_en,category,price,cost,image,description,personalizable,active,updated_at FROM products"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id LIMIT ? OFFSET ?")
    return all_(con, sql, (*args, min(limit, 1000), offset))


def get_product(con, sku: str) -> dict:
    p = one(con, "SELECT * FROM products WHERE sku=?", (sku,))
    if not p:
        raise Err(404, f"Không có sản phẩm {sku!r}")
    p.pop("search", None)
    return p


def upsert_products(con, items: list[dict]) -> dict:
    created = updated = 0
    with tx(con):
        for it in items:
            sku = clip(it.get("sku"), 120)
            if not sku or not it.get("name") or it.get("price") is None:
                raise Err(400, f"Sản phẩm thiếu sku/name/price: {it!r}"[:200])
            rec = {k: it.get(k) for k in FIELDS if k in it}
            rec["price"] = int(rec["price"])
            if rec["price"] < 0:
                raise Err(400, f"Giá âm: {sku}")
            ex = one(con, "SELECT * FROM products WHERE sku=?", (sku,))
            t = now()
            if ex:
                merged = {**ex, **rec}
                sets = "".join(f"{k}=?," for k in rec)
                con.execute(f"UPDATE products SET {sets} search=?, updated_at=? WHERE sku=?",
                            (*rec.values(), _search(merged), t, sku))
                updated += 1
            else:
                rec.setdefault("active", 1)
                cols = ",".join(rec)
                con.execute(f"INSERT INTO products(sku,{cols},search,created_at,updated_at) VALUES(?{',?' * len(rec)},?,?,?)",
                            (sku, *rec.values(), _search({**rec, "sku": sku}), t, t))
                created += 1
    return {"created": created, "updated": updated}


def update_product(con, sku: str, data: dict) -> dict:
    cur = get_product(con, sku)
    upsert_products(con, [{**{k: v for k, v in data.items() if k in FIELDS}, "sku": sku,
                           "name": data.get("name") or cur["name"], "price": data.get("price", cur["price"])}])
    return get_product(con, sku)


def parse_data_js(text: str) -> dict:
    """Read the storefront's js/data.js (window.CATALOG = {...};)."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise Err(400, "Không đọc được CATALOG trong data.js")
    return json.loads(m.group(0))


def import_catalog(con, catalog: dict, site_url: str) -> dict:
    """Upsert every storefront product (sku = slug) and the shop's shipping rule."""
    items = [{
        "sku": p["slug"], "name": p["name"], "name_en": p.get("name_en"), "category": p.get("cat"),
        "price": p["price"], "image": f"{site_url}/{p['img']}" if p.get("img") else None,
        "description": p.get("desc"), "personalizable": int(bool(p.get("pz"))), "active": 1,
    } for p in catalog.get("products", [])]
    res = upsert_products(con, items)
    shop = catalog.get("shop") or {}
    cur = settings.shop(con)
    cur.update({k2: shop[k1] for k1, k2 in (("name", "name"), ("shipFee", "ship_fee"), ("freeShipFrom", "free_ship_from"))
                if k1 in shop})
    cur["colors"] = [c.get("name") for c in catalog.get("colors", [])]
    settings.put(con, "shop", cur)
    return {**res, "total": len(items)}


def product_url(site_url: str, sku: str) -> str:
    return f"{site_url}/#/p/{sku}"
