"""Dashboard numbers."""
from __future__ import annotations

import datetime as dt

from ..db import all_, one
from ..util import ts


def dashboard(con, days: int = 30) -> dict:
    since = ts(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days))
    live = "status NOT IN ('cancelled','returned')"
    rev = one(con, f"SELECT COUNT(*) n, COALESCE(SUM(total),0) revenue FROM orders WHERE {live} AND created_at>=?", (since,))
    by_status = {r["status"]: r["n"] for r in all_(con, "SELECT status, COUNT(*) n FROM orders GROUP BY status")}
    by_source = all_(con, f"SELECT source, COUNT(*) orders, COALESCE(SUM(total),0) revenue FROM orders "
                          f"WHERE {live} AND created_at>=? GROUP BY source ORDER BY revenue DESC", (since,))
    daily = all_(con, f"SELECT substr(created_at,1,10) day, COUNT(*) orders, SUM(total) revenue FROM orders "
                      f"WHERE {live} AND created_at>=? GROUP BY day ORDER BY day", (since,))
    top = all_(con, "SELECT i.sku, i.name, SUM(i.qty) qty, SUM(i.qty*i.unit_price) revenue FROM order_items i "
                    "JOIN orders o ON o.id=i.order_id WHERE o.status NOT IN ('cancelled','returned') AND o.created_at>=? "
                    "GROUP BY i.sku, i.name ORDER BY qty DESC LIMIT 10", (since,))
    return {
        "days": days,
        "orders": rev["n"], "revenue": rev["revenue"],
        "avg_order": rev["revenue"] // rev["n"] if rev["n"] else 0,
        "orders_by_status": by_status,
        "to_process": sum(by_status.get(s, 0) for s in ("new", "confirmed", "printing")),
        "by_source": by_source, "daily": daily, "top_products": top,
        "customers": one(con, "SELECT COUNT(*) n FROM customers")["n"],
        "new_customers": one(con, "SELECT COUNT(*) n FROM customers WHERE created_at>=?", (since,))["n"],
        "unread_conversations": one(con, "SELECT COUNT(*) n FROM conversations WHERE unread>0 AND status='open'")["n"],
        "open_tasks": one(con, "SELECT COUNT(*) n FROM tasks WHERE done=0")["n"],
        "scheduled_posts": one(con, "SELECT COUNT(*) n FROM posts WHERE status='scheduled'")["n"],
    }
