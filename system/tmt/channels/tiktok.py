"""TikTok Shop (Open API 202309): import orders. Signing per TikTok Shop partner docs — unverified until a shop is connected."""
from __future__ import annotations

import hashlib
import hmac
import json
import time

from .base import Channel, ChannelError, http

API = "https://open-api.tiktokglobalshop.com"
STATUS = {"UNPAID": "new", "ON_HOLD": "new", "AWAITING_SHIPMENT": "confirmed", "PARTIALLY_SHIPPING": "shipping",
          "AWAITING_COLLECTION": "shipping", "IN_TRANSIT": "shipping", "DELIVERED": "delivered",
          "COMPLETED": "delivered", "CANCELLED": "cancelled"}


def sign(secret: str, path: str, params: dict, body: str = "") -> str:
    keys = sorted(k for k in params if k not in ("sign", "access_token"))
    s = path + "".join(f"{k}{params[k]}" for k in keys) + body
    s = secret + s + secret
    return hmac.new(secret.encode(), s.encode(), hashlib.sha256).hexdigest()


class TikTokShop(Channel):
    name = "tiktok"
    label = "TikTok Shop"
    caps = {"orders"}
    KEYS = ("app_key", "app_secret", "access_token", "refresh_token", "shop_cipher")
    REQUIRED = ("app_key", "app_secret", "access_token", "shop_cipher")
    SECRET_KEYS = ("app_secret", "access_token", "refresh_token")
    note = ("Cần tài khoản TikTok Shop Partner + app được duyệt, ủy quyền shop để có access_token và shop_cipher. "
            "Webhook (tùy chọn): https://tmt-craft.com/webhooks/tiktok. Tích hợp chưa kiểm chứng với shop thật.")

    def _call(self, method: str, path: str, query: dict | None = None, body: dict | None = None) -> dict:
        self.need()
        params = {"app_key": self.cfg["app_key"], "timestamp": str(int(time.time())),
                  "shop_cipher": self.cfg["shop_cipher"], **(query or {})}
        raw = json.dumps(body, separators=(",", ":")) if body is not None else ""
        params["sign"] = sign(self.cfg["app_secret"], path, params, raw)
        with http(30) as c:
            r = c.request(method, API + path, params=params, content=raw or None,
                          headers={"x-tts-access-token": self.cfg["access_token"], "content-type": "application/json"})
        self.raise_for(r, f"TikTok {path}")
        j = r.json()
        if j.get("code") not in (0, None):
            raise ChannelError(f"TikTok {path}: {j.get('code')} {j.get('message')}")
        return j.get("data") or {}

    def verify_signature(self, raw: bytes, header: str | None) -> bool:
        if not header or not self.cfg.get("app_secret"):
            return False
        exp = hmac.new(self.cfg["app_secret"].encode(), self.cfg["app_key"].encode() + raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(exp, header)

    @staticmethod
    def to_order(o: dict) -> dict:
        addr = o.get("recipient_address") or {}
        items = [{"sku": li.get("seller_sku") or None, "name": li.get("product_name") or li.get("sku_name") or "Sản phẩm TikTok",
                  "qty": 1, "unit_price": int(float(li.get("sale_price") or 0))} for li in o.get("line_items") or []]
        pay = o.get("payment") or {}
        return {"external_id": o["id"], "status": STATUS.get(o.get("status"), "new"), "items": items or
                [{"name": "Đơn TikTok", "qty": 1, "unit_price": int(float(pay.get("total_amount") or 0))}],
                "shipping_fee": int(float(pay.get("shipping_fee") or 0)), "total": int(float(pay.get("total_amount") or 0)),
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(o.get("create_time") or time.time()))),
                "buyer": {"id": o.get("user_id"), "name": addr.get("name"), "phone": addr.get("phone_number"),
                          "address": addr.get("full_address")}, "note": o.get("buyer_message")}

    def fetch_orders(self, since: int) -> list[dict]:
        out, token = [], None
        for _ in range(20):
            q = {"page_size": "50", **({"page_token": token} if token else {})}
            d = self._call("POST", "/order/202309/orders/search", q, {"update_time_ge": since})
            out += [self.to_order(o) for o in d.get("orders") or []]
            token = d.get("next_page_token")
            if not token:
                break
        return out

    def check(self) -> dict:
        d = self._call("GET", "/seller/202309/shops")
        return {"ok": True, "shops": [s.get("name") for s in d.get("shops") or []]}
