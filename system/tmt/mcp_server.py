"""`tmt-mcp` — MCP server (stdio) exposing the TMT Craft CRM to AI assistants.
Uses the same API + token as the CLI (~/.config/tmt-craft/cli.json or TMT_URL/TMT_TOKEN)."""
from __future__ import annotations

from typing import Literal

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

from .client import ApiError, Client

mcp = FastMCP("tmt-craft", instructions=(
    "CRM của TMT Craft (shop quà in 3D cá nhân hóa, tmt-craft.com). Tiền là VND (số nguyên). "
    "Thời gian ISO; giờ không có múi giờ được hiểu là giờ Việt Nam. Trạng thái đơn: new → confirmed → printing → "
    "shipping → delivered (hoặc cancelled/returned). Trước khi gửi tin cho khách hoặc đăng bài công khai, "
    "hãy xác nhận nội dung với người dùng."))

_cl: Client | None = None


def cl() -> Client:
    global _cl
    if _cl is None:
        _cl = Client()
    return _cl


def call(method: str, path: str, body=None, **params):
    try:
        return cl().req(method, path, params, body)
    except ApiError as e:
        return {"error": e.msg, "status": e.status}


@mcp.tool()
def get_stats(days: int = 30) -> dict:
    """Dashboard: orders, revenue, orders by status/source, top products, unread chats, open tasks for the last N days."""
    return call("GET", "/api/stats", days=days)


@mcp.tool()
def search_customers(query: str | None = None, stage: Literal["lead", "customer", "vip", "lost"] | None = None,
                     tag: str | None = None, limit: int = 20) -> list | dict:
    """Search customers by name/phone/email/social display name (accent-insensitive)."""
    return call("GET", "/api/customers", q=query, stage=stage, tag=tag, limit=limit)


@mcp.tool()
def get_customer(customer_id: int) -> dict:
    """Full customer profile: contact, channel identities, orders, conversations, activity notes, tasks."""
    return call("GET", f"/api/customers/{customer_id}")


@mcp.tool()
def create_customer(name: str, phone: str | None = None, email: str | None = None, address: str | None = None,
                    tags: list[str] | None = None) -> dict:
    """Create a customer. Fails with 409 if the phone/email already belongs to someone (then use update_customer)."""
    return call("POST", "/api/customers", {"name": name, "phone": phone, "email": email, "address": address, "tags": tags or []})


@mcp.tool()
def update_customer(customer_id: int, name: str | None = None, phone: str | None = None, email: str | None = None,
                    address: str | None = None, stage: Literal["lead", "customer", "vip", "lost"] | None = None,
                    tags: list[str] | None = None, notes: str | None = None) -> dict:
    """Update customer fields; only the given fields change. tags replaces the whole tag list."""
    body = {k: v for k, v in dict(name=name, phone=phone, email=email, address=address, stage=stage, tags=tags,
                                  notes=notes).items() if v is not None}
    return call("PATCH", f"/api/customers/{customer_id}", body)


@mcp.tool()
def add_note(customer_id: int, text: str) -> dict:
    """Add a note to a customer's activity timeline."""
    return call("POST", f"/api/customers/{customer_id}/notes", {"text": text})


@mcp.tool()
def merge_customers(keep_id: int, drop_id: int) -> dict:
    """Merge duplicate customer drop_id into keep_id (orders, chats, notes move over; drop_id is deleted)."""
    return call("POST", "/api/customers/merge", {"keep": keep_id, "drop": drop_id})


@mcp.tool()
def list_orders(status: str | None = None, source: str | None = None, query: str | None = None,
                since: str | None = None, customer_id: int | None = None, limit: int = 30) -> list | dict:
    """List orders, newest first. status may be comma-separated (e.g. 'new,confirmed'). source: web, manual, shopee,
    tiktok, facebook, zalo… query matches code/phone/name/external id."""
    return call("GET", "/api/orders", status=status, source=source, q=query, since=since, customer_id=customer_id, limit=limit)


@mcp.tool()
def get_order(order: str) -> dict:
    """Order detail by code (TMT-...) or id: items, personalization, shipping, history, allowed next statuses."""
    return call("GET", f"/api/orders/{order}")


@mcp.tool()
def create_order(items: list[dict], customer_id: int | None = None, customer_name: str | None = None,
                 phone: str | None = None, address: str | None = None, payment_method: Literal["cod", "bank", "cash"] = "cod",
                 source: str = "manual", shipping_fee: int | None = None, discount: int | None = None,
                 note: str | None = None) -> dict:
    """Create an order (e.g. taken over chat). items: [{sku, qty, color?, text? (personalization), unit_price? }].
    Prices default to catalog prices; shipping fee defaults to the shop rule. Give customer_id or name+phone+address."""
    body = {"items": items, "payment_method": payment_method, "source": source, "note": note}
    if customer_id:
        body["customer_id"] = customer_id
    else:
        body["customer"] = {"name": customer_name, "phone": phone, "address": address}
    if shipping_fee is not None:
        body["shipping_fee"] = shipping_fee
    if discount is not None:
        body["discount"] = discount
    return call("POST", "/api/orders", body)


@mcp.tool()
def update_order_status(order: str, status: Literal["new", "confirmed", "printing", "shipping", "delivered", "cancelled", "returned"],
                        note: str | None = None, force: bool = False) -> dict:
    """Move an order along the pipeline. Only allowed next steps unless force=true."""
    return call("POST", f"/api/orders/{order}/status", {"status": status, "note": note, "force": force})


@mcp.tool()
def update_order(order: str, tracking_code: str | None = None, carrier: str | None = None,
                 payment_status: Literal["unpaid", "paid", "refunded"] | None = None, discount: int | None = None,
                 shipping_fee: int | None = None, note: str | None = None, ship_address: str | None = None) -> dict:
    """Update shipping/payment details of an order."""
    body = {k: v for k, v in dict(tracking_code=tracking_code, carrier=carrier, payment_status=payment_status, discount=discount,
                                  shipping_fee=shipping_fee, note=note, ship_address=ship_address).items() if v is not None}
    return call("PATCH", f"/api/orders/{order}", body)


@mcp.tool()
def list_conversations(channel: str | None = None, unread_only: bool = False, include_closed: bool = False,
                       limit: int = 30) -> list | dict:
    """Unified inbox across website, Facebook, Instagram, Zalo. Newest first."""
    return call("GET", "/api/conversations", channel=channel, unread=unread_only or None,
                status="all" if include_closed else "open", limit=limit)


@mcp.tool()
def get_conversation(conversation_id: int, limit: int = 50) -> dict:
    """Messages of one conversation (marks it read)."""
    return call("GET", f"/api/conversations/{conversation_id}", limit=limit)


@mcp.tool()
def reply_conversation(conversation_id: int, text: str) -> dict:
    """Send a reply to the customer on the conversation's channel. Confirm wording with the user first."""
    return call("POST", f"/api/conversations/{conversation_id}/reply", {"text": text})


@mcp.tool()
def list_products(query: str | None = None, category: str | None = None, include_inactive: bool = False) -> list | dict:
    """Catalog (sku, name, category, price in VND, image)."""
    return call("GET", "/api/products", q=query, category=category, active=None if include_inactive else True)


@mcp.tool()
def update_product(sku: str, price: int | None = None, cost: int | None = None, active: bool | None = None,
                   name: str | None = None, description: str | None = None) -> dict:
    """Change a product's price/cost/active/name/description in the CRM catalog."""
    body = {k: (int(v) if isinstance(v, bool) else v) for k, v in dict(price=price, cost=cost, active=active, name=name,
                                                                         description=description).items() if v is not None}
    return call("PATCH", f"/api/products/{sku}", body)


@mcp.tool()
def create_product(sku: str, name: str, price: int, category: Literal["tt", "dc", "cn", "mh", "lv"],
                   description: str | None = None, name_en: str | None = None, cost: int | None = None,
                   personalizable: bool = False, image: str | None = None, active: bool = True) -> dict:
    """Add a new product to the CRM catalog. sku: lowercase slug, must not exist yet (use update_product to change one).
    price/cost in VND. category: tt=Trang trí, dc=Đồ chơi, cn=Cá nhân hóa, mh=Mô hình, lv=Góc làm việc.
    Note: the public website lists products from its own js/data.js; adding here does not show it on the site."""
    cur = call("GET", f"/api/products/{sku}")
    if "error" not in cur:
        return {"error": f"SKU '{sku}' đã tồn tại ({cur.get('name')}); dùng update_product để sửa", "status": 409}
    if cur.get("status") != 404:
        return cur
    r = call("POST", "/api/products/import", {"products": [{
        "sku": sku, "name": name, "name_en": name_en, "price": price, "cost": cost, "category": category,
        "description": description, "personalizable": int(personalizable), "image": image, "active": int(active)}]})
    return r if "error" in r else call("GET", f"/api/products/{sku}")


@mcp.tool()
def create_post(channels: list[Literal["facebook", "instagram", "pinterest"]], body: str | None = None,
                product_sku: str | None = None, image_url: str | None = None, link: str | None = None,
                title: str | None = None, scheduled_at: str | None = None, publish_now: bool = False) -> dict:
    """Create a social post. With product_sku, image/link/title are filled from the product. scheduled_at (VN time)
    schedules it; publish_now posts immediately; neither = draft. Confirm with the user before publishing."""
    return call("POST", "/api/posts", {"channels": channels, "body": body, "product_sku": product_sku, "image_url": image_url,
                                       "link": link, "title": title, "scheduled_at": scheduled_at, "publish_now": publish_now})


@mcp.tool()
def publish_post(post_id: int) -> dict:
    """Publish (or retry failed channels of) a post now."""
    return call("POST", f"/api/posts/{post_id}/publish")


@mcp.tool()
def list_posts(status: str | None = None) -> list | dict:
    """Posts with per-channel results. status: draft, scheduled, published, partial, failed."""
    return call("GET", "/api/posts", status=status)


@mcp.tool()
def channel_status() -> list | dict:
    """Which channels are connected and what credentials are missing (secrets are masked)."""
    return call("GET", "/api/channels")


@mcp.tool()
def sync_marketplaces(channel: Literal["tiktok", "shopee"] | None = None) -> dict:
    """Pull recent orders from TikTok Shop / Shopee into the CRM now."""
    return call("POST", "/api/sync", channel=channel)


@mcp.tool()
def list_tasks(include_done: bool = False) -> list | dict:
    """Follow-up tasks (call back, ship, check payment...)."""
    return call("GET", "/api/tasks", include_done=include_done or None)


@mcp.tool()
def add_task(title: str, customer_id: int | None = None, order_id: int | None = None, due_at: str | None = None) -> dict:
    """Create a follow-up task, optionally linked to a customer/order, with a due time (VN time)."""
    return call("POST", "/api/tasks", {"title": title, "customer_id": customer_id, "order_id": order_id, "due_at": due_at})


@mcp.tool()
def complete_task(task_id: int) -> dict:
    """Mark a task done."""
    return call("PATCH", f"/api/tasks/{task_id}", {"done": True})


def main():
    mcp.run()


if __name__ == "__main__":
    main()
