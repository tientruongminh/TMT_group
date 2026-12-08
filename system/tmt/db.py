"""SQLite storage. One file, WAL mode, schema versioned with PRAGMA user_version."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

SCHEMA = [
    # v1
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL);

    CREATE TABLE users (
      id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, pw_hash TEXT NOT NULL, created_at TEXT NOT NULL);

    CREATE TABLE tokens (
      id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
      name TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('session','api')),
      hash TEXT NOT NULL UNIQUE, prefix TEXT NOT NULL,
      created_at TEXT NOT NULL, expires_at TEXT, last_used_at TEXT);

    CREATE TABLE products (
      id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, name TEXT NOT NULL, name_en TEXT,
      category TEXT, price INTEGER NOT NULL CHECK (price >= 0), cost INTEGER,
      image TEXT, description TEXT, personalizable INTEGER NOT NULL DEFAULT 0,
      active INTEGER NOT NULL DEFAULT 1, search TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL);

    CREATE TABLE customers (
      id INTEGER PRIMARY KEY, name TEXT, phone TEXT UNIQUE, email TEXT, address TEXT,
      stage TEXT NOT NULL DEFAULT 'lead' CHECK (stage IN ('lead','customer','vip','lost')),
      tags TEXT NOT NULL DEFAULT '[]', notes TEXT, source TEXT,
      orders_count INTEGER NOT NULL DEFAULT 0, total_spent INTEGER NOT NULL DEFAULT 0,
      search TEXT NOT NULL DEFAULT '', last_contact_at TEXT,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE INDEX customers_email ON customers(email);

    CREATE TABLE identities (
      id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      channel TEXT NOT NULL, external_id TEXT NOT NULL, display_name TEXT, created_at TEXT NOT NULL,
      UNIQUE (channel, external_id));

    CREATE TABLE orders (
      id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
      customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
      source TEXT NOT NULL, external_id TEXT,
      status TEXT NOT NULL DEFAULT 'new',
      payment_method TEXT NOT NULL DEFAULT 'cod', payment_status TEXT NOT NULL DEFAULT 'unpaid',
      subtotal INTEGER NOT NULL, shipping_fee INTEGER NOT NULL DEFAULT 0, discount INTEGER NOT NULL DEFAULT 0,
      total INTEGER NOT NULL,
      ship_name TEXT, ship_phone TEXT, ship_address TEXT, carrier TEXT, tracking_code TEXT,
      note TEXT, lang TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      UNIQUE (source, external_id));
    CREATE INDEX orders_status ON orders(status, created_at);
    CREATE INDEX orders_customer ON orders(customer_id);

    CREATE TABLE order_items (
      id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
      sku TEXT, name TEXT NOT NULL, qty INTEGER NOT NULL CHECK (qty > 0), unit_price INTEGER NOT NULL,
      color TEXT, personalization TEXT);

    CREATE TABLE order_events (
      id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
      status TEXT, note TEXT, actor TEXT, at TEXT NOT NULL);

    CREATE TABLE conversations (
      id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
      channel TEXT NOT NULL, thread_id TEXT NOT NULL, recipient_id TEXT,
      status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
      unread INTEGER NOT NULL DEFAULT 0, last_message_at TEXT, last_inbound_at TEXT, preview TEXT,
      created_at TEXT NOT NULL, UNIQUE (channel, thread_id));
    CREATE INDEX conversations_recent ON conversations(status, last_message_at);

    CREATE TABLE messages (
      id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
      direction TEXT NOT NULL CHECK (direction IN ('in','out')), text TEXT, attachments TEXT,
      external_id TEXT, status TEXT NOT NULL DEFAULT 'ok', error TEXT, author TEXT, at TEXT NOT NULL);
    CREATE UNIQUE INDEX messages_ext ON messages(conversation_id, external_id) WHERE external_id IS NOT NULL;
    CREATE INDEX messages_conv ON messages(conversation_id, at);

    CREATE TABLE activities (
      id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
      kind TEXT NOT NULL, text TEXT NOT NULL, author TEXT, at TEXT NOT NULL);

    CREATE TABLE tasks (
      id INTEGER PRIMARY KEY, title TEXT NOT NULL,
      customer_id INTEGER REFERENCES customers(id) ON DELETE CASCADE,
      order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
      due_at TEXT, done INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, done_at TEXT);

    CREATE TABLE posts (
      id INTEGER PRIMARY KEY, title TEXT, body TEXT NOT NULL, link TEXT, image_url TEXT, product_sku TEXT,
      channels TEXT NOT NULL, scheduled_at TEXT,
      status TEXT NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft','scheduled','publishing','published','partial','failed')),
      results TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE INDEX posts_due ON posts(status, scheduled_at);

    CREATE TABLE webhook_log (
      id INTEGER PRIMARY KEY, channel TEXT NOT NULL, ok INTEGER NOT NULL, note TEXT, payload TEXT, at TEXT NOT NULL);
    """,
]


def connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=15, check_same_thread=False, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=15000")
    return con


def migrate(con: sqlite3.Connection) -> int:
    v = con.execute("PRAGMA user_version").fetchone()[0]
    for i, sql in enumerate(SCHEMA[v:], start=v + 1):
        con.executescript("BEGIN;" + sql + f";PRAGMA user_version={i};COMMIT;")
    return len(SCHEMA)


@contextmanager
def tx(con: sqlite3.Connection):
    """Explicit transaction (connections run in autocommit mode otherwise)."""
    if con.in_transaction:
        yield con
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def one(con, sql, args=()) -> dict | None:
    r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def all_(con, sql, args=()) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args).fetchall()]
