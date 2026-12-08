"""Runtime configuration, read from environment variables (systemd EnvironmentFile on the server).

Channel credentials can also be set at runtime through the API (stored in the database);
those values override the environment. See channels/base.py.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _list(v: str | None) -> list[str]:
    return [x.strip() for x in (v or "").split(",") if x.strip()]


@dataclass
class Config:
    db_path: str = field(default_factory=lambda: os.environ.get("TMT_DB", "tmt.db"))
    site_url: str = field(default_factory=lambda: os.environ.get("TMT_SITE_URL", "https://tmt-craft.com").rstrip("/"))
    public_origins: list[str] = field(default_factory=lambda: _list(os.environ.get(
        "TMT_PUBLIC_ORIGINS", "https://tmt-craft.com,https://www.tmt-craft.com,http://localhost:8765,http://127.0.0.1:8765")))
    jobs: bool = field(default_factory=lambda: os.environ.get("TMT_JOBS", "1") == "1")
    session_hours: int = field(default_factory=lambda: int(os.environ.get("TMT_SESSION_HOURS", "12")))
    # Behind nginx: trust X-Real-IP for rate limiting.
    trust_proxy: bool = field(default_factory=lambda: os.environ.get("TMT_TRUST_PROXY", "1") == "1")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)
