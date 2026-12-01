"""Signed session tickets.

The control plane decides *whether* a user may stream and for *how long*; the worker only
verifies. A ticket is `base64url(json payload) + "." + base64url(HMAC-SHA256)` using a
secret shared over the private tunnel. The worker never talks to the database, so a
compromised worker cannot mint minutes.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import asdict, dataclass


class TicketError(ValueError):
    pass


@dataclass(frozen=True)
class Ticket:
    session_id: str
    user_id: str
    voice_id: str
    allowed_seconds: int  # hard cap the worker enforces (close 4402)
    exp: int  # unix seconds; a ticket must be used soon after issue


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_ticket(ticket: Ticket, secret: bytes) -> str:
    if len(secret) < 32:
        raise TicketError("secret must be at least 32 bytes")
    body = _b64(json.dumps(asdict(ticket), separators=(",", ":"), sort_keys=True).encode())
    mac = hmac.new(secret, body.encode(), hashlib.sha256).digest()
    return f"{body}.{_b64(mac)}"


def verify_ticket(token: str, secret: bytes, now: float | None = None) -> Ticket:
    try:
        body, mac = token.split(".", 1)
    except ValueError as e:
        raise TicketError("malformed ticket") from e
    want = hmac.new(secret, body.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(want, _unb64(mac)):
        raise TicketError("bad signature")
    try:
        ticket = Ticket(**json.loads(_unb64(body)))
    except (TypeError, ValueError) as e:
        raise TicketError("bad payload") from e
    if ticket.exp < (time.time() if now is None else now):
        raise TicketError("expired")
    return ticket
