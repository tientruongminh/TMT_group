"""Shopee Open Platform v2: import orders. Signing per Shopee docs — unverified until a shop is connected."""
from __future__ import annotations

import hashlib
import hmac
import time

from .base import Channel, ChannelError, http

STATUS = {"UNPAID": "new", "READY_TO_SHIP": "confirmed", "PROCESSED": "printing", "RETRY_SHIP": "shipping",
          "SHIPPED": "shipping", "TO_CONFIRM_RECEIVE": "shipping", "COMPLETED": "delivered", "IN_CANCEL": "new",
          "CANCELLED": "cancelled", "TO_RETURN": "returned"}


class Shopee(Channel):
    name = "shopee"
    label = "Shopee"
    caps = {"orders"}
    KEYS = ("partner_id", "partner_key", "shop_id", "access_token", "refresh_token", "host")
    REQUIRED = ("partner_id", "partner_key", "shop_id", "access_token")
    SECRET_KEYS = ("partner_key", "access_token", "refresh_token")
    note = ("Cần tài khoản Shopee Open Platform (partner) + app Live, ủy quyền shop. Push URL: "
            "https://tmt-craft.com/webhooks/shopee. Tích hợp chưa kiểm chứng với shop thật.")

    @property
    def host(self):
        return self.cfg.get("host") or "https://partner.shopeemobile.com"

    def _sig(self, path: str, t: int) -> str:
        base = f"{self.cfg['partner_id']}{path}{t}{self.cfg['access_token']}{self.cfg['shop_id']}"
        return hmac.new(self.cfg["partner_key"].encode(), base.encode(), hashlib.sha256).hexdigest()

    def _get(self, path: str, params: dict) -> dict:
        self.need()
        t = int(time.time())
        q = {"partner_id": int(self.cfg["partner_id"]), "timestamp": t, "access_token": self.cfg["access_token"],
             "shop_id": int(self.cfg["shop_id"]), "sign": self._sig(path, t), **params}
        with http(30) as c:
            r = c.get(self.host + path, params=q)
        self.raise_for(r, f"Shopee {path}")
        j = r.json()
        if j.get("error"):
            raise ChannelError(f"Shopee {path}: {j.get('error')} {j.get('message')}")
        return j.get("response") or {}

    def verify_signature(self, url: str, raw: bytes, header: str | None) -> bool:
        if not header or not self.cfg.get("partner_key"):
            return False
        exp = hmac.new(self.cfg["partner_key"].encode(), url.encode() + b"|" + raw, hashlib.sha256).hexdigest()
        return hmac.compare_digest(exp, header)

    @staticmethod
    def to_order(o: dict) -> dict:
        addr = o.get("recipient_address") or {}
        items = [{"sku": it.get("model_sku") or it.get("item_sku") or None, "name": it.get("item_name") or "Sản phẩm Shopee",
                  "qty": int(it.get("model_quantity_purchased") or 1),
                  "unit_price": int(float(it.get("model_discounted_price") or it.get("model_original_price") or 0)),
                  "color": it.get("model_name") or None} for it in o.get("item_list") or []]
        return {"external_id": o["order_sn"], "status": STATUS.get(o.get("order_status"), "new"),
                "items": items or [{"name": "Đơn Shopee", "qty": 1, "unit_price": int(float(o.get("total_amount") or 0))}],
                "shipping_fee": int(float(o.get("estimated_shipping_fee") or 0)),
                "total": int(float(o["total_amount"])) if o.get("total_amount") is not None else None,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(o.get("create_time") or time.time()))),
                "buyer": {"id": o.get("buyer_user_id"), "name": addr.get("name") or o.get("buyer_username"),
                          "phone": addr.get("phone"), "address": addr.get("full_address")},
                "note": o.get("message_to_seller") or None}

    def fetch_orders(self, since: int) -> list[dict]:
        sns, cursor, now_t = [], "", int(time.time())
        start = max(since, now_t - 15 * 86400)  # Shopee caps the window at 15 days
        for _ in range(20):
            d = self._get("/api/v2/order/get_order_list", {"time_range_field": "update_time", "time_from": start,
                                                           "time_to": now_t, "page_size": 100, "cursor": cursor})
            sns += [o["order_sn"] for o in d.get("order_list") or []]
            if not d.get("more"):
                break
            cursor = d.get("next_cursor") or ""
        out = []
        fields = "buyer_user_id,buyer_username,recipient_address,item_list,total_amount,estimated_shipping_fee,message_to_seller"
        for i in range(0, len(sns), 50):
            d = self._get("/api/v2/order/get_order_detail", {"order_sn_list": ",".join(sns[i:i + 50]),
                                                             "response_optional_fields": fields})
            out += [self.to_order(o) for o in d.get("order_list") or []]
        return out

    def check(self) -> dict:
        d = self._get("/api/v2/shop/get_shop_info", {})
        return {"ok": True, "shop": d.get("shop_name") if d else None}
