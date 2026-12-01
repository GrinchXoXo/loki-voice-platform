"""Settings come from the environment only (12-factor). Nothing secret has a default."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str | None = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise RuntimeError(f"{name} is required")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./loki.db"))
    ticket_secret: bytes = field(default_factory=lambda: _env("TICKET_SECRET").encode())
    public_ws_url: str = field(default_factory=lambda: _env("PUBLIC_WS_URL", "ws://localhost:8080/worker/ws"))
    worker_controller: str = field(default_factory=lambda: _env("WORKER_CONTROLLER", "local"))
    worker_health_url: str = field(default_factory=lambda: _env("WORKER_HEALTH_URL", "http://worker:8765/health"))
    aws_instance_id: str = field(default_factory=lambda: _env("AWS_WORKER_INSTANCE_ID", ""))
    idle_stop_seconds: int = field(default_factory=lambda: int(_env("WORKER_IDLE_STOP_SECONDS", "600")))
    ticket_ttl_seconds: int = field(default_factory=lambda: int(_env("TICKET_TTL_SECONDS", "60")))
    demo_seed: bool = field(default_factory=lambda: _env("DEMO_SEED", "0") == "1")


def load() -> Settings:
    return Settings()
