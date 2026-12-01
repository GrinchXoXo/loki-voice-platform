"""Loki control plane (reference implementation).

Real product code is closed source; this service reproduces the *platform* behaviour:
entitlement, one live session per user, signed tickets, 202 warm-up for an on-demand GPU,
crash-safe billing capped at the ticket allowance, and per-client revenue tagging.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import logging
import time
from contextvars import ContextVar

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from loki_common import Ticket, sign_ticket

from . import config, controller, metrics
from .db import StreamSession, User, active_session, make_sessionmaker

log = logging.getLogger("loki.api")
CLIENTS = {"android", "desktop", "obs", "web"}
_client: ContextVar[str | None] = ContextVar("client", default=None)
SWEEP_GRACE_S = 900


class StartBody(BaseModel):
    voice_id: str


class EndedBody(BaseModel):
    used_seconds: int


def internal_signature(secret: bytes, body: bytes) -> str:
    # Domain-separated from ticket MACs so one can never be replayed as the other.
    return hmac.new(secret, b"internal:" + body, hashlib.sha256).hexdigest()


def create_app(settings: config.Settings | None = None, worker: controller.WorkerController | None = None) -> FastAPI:
    settings = settings or config.load()
    SessionLocal = make_sessionmaker(settings.database_url)
    worker = worker or controller.build(
        settings.worker_controller, settings.worker_health_url, settings.aws_instance_id
    )
    state = {"last_activity": time.monotonic()}

    def db():
        with SessionLocal() as s:
            yield s

    def current_user(x_demo_user: str = Header(...), s: Session = Depends(db)) -> User:
        # Production verifies a Firebase ID token here (verified email required for admin routes).
        user = s.get(User, x_demo_user)
        if user is None:
            raise HTTPException(401, "unknown user")
        return user

    def sweep_stale(s: Session) -> int:
        """Settle sessions whose worker report never arrived (worker crashed, tunnel down).

        A session can't outlive its allowance, so anything older than allowance + grace is over.
        It is settled at 0 seconds: when the platform loses the evidence, the user doesn't pay.
        """
        now = int(time.time())
        stale = s.scalars(
            select(StreamSession).where(
                StreamSession.status == "issued",
                StreamSession.created_at + StreamSession.allowed_seconds + SWEEP_GRACE_S < now,
            )
        ).all()
        for sess in stale:
            _charge(s, sess, 0)
        return len(stale)

    async def reaper():
        while True:
            await asyncio.sleep(30)
            with SessionLocal() as s:
                sweep_stale(s)
                live = s.scalar(select(func.count()).where(StreamSession.status == "issued")) or 0
            metrics.ACTIVE_SESSIONS.set(live)
            if live:
                state["last_activity"] = time.monotonic()
            elif time.monotonic() - state["last_activity"] > settings.idle_stop_seconds:
                with contextlib.suppress(Exception):
                    if worker.state() != "stopped":
                        await asyncio.to_thread(worker.stop)
                state["last_activity"] = time.monotonic()

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.demo_seed:
            with SessionLocal() as s:
                if s.get(User, "demo") is None:
                    s.add(User(id="demo", balance_seconds=600))
                    s.commit()
        task = asyncio.create_task(reaper())
        yield
        task.cancel()

    app = FastAPI(title="Loki Voice Platform API", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def client_tag(request: Request, call_next):
        raw = (request.headers.get("x-loki-client") or "").lower()
        token = _client.set(raw if raw in CLIENTS else None)
        try:
            return await call_next(request)
        finally:
            _client.reset(token)

    @app.get("/health")
    def health(s: Session = Depends(db)):
        s.execute(select(1))
        return {"ok": True, "db": "ok"}

    @app.get("/metrics")
    def prom():
        return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/v1/me")
    def me(user: User = Depends(current_user)):
        return {"id": user.id, "balance_seconds": user.balance_seconds}

    @app.post("/v1/sessions", status_code=201)
    async def start(body: StartBody, response: Response, user: User = Depends(current_user), s: Session = Depends(db)):
        if user.balance_seconds <= 0:
            metrics.SESSIONS_REJECTED.labels("no_minutes").inc()
            raise HTTPException(402, "out of minutes")
        if active_session(s, user.id):
            metrics.SESSIONS_REJECTED.labels("already_live").inc()
            raise HTTPException(409, "a session is already live on this account")
        ws = await asyncio.to_thread(worker.ensure_started)
        metrics.WORKER_READY.set(1 if ws == "ready" else 0)
        state["last_activity"] = time.monotonic()
        if ws != "ready":
            return JSONResponse({"status": "warming", "retry_after": 5}, status_code=202, headers={"Retry-After": "5"})
        client = _client.get()
        sess = StreamSession(
            user_id=user.id, voice_id=body.voice_id, allowed_seconds=user.balance_seconds, client=client
        )
        s.add(sess)
        s.commit()
        exp = int(time.time()) + settings.ticket_ttl_seconds
        ticket = Ticket(sess.id, user.id, body.voice_id, sess.allowed_seconds, exp)
        metrics.SESSIONS_ISSUED.labels(client or "android").inc()
        signed = sign_ticket(ticket, settings.ticket_secret)
        return {"session_id": sess.id, "ticket": signed, "ws_url": settings.public_ws_url}

    def _charge(s: Session, sess: StreamSession, used: int) -> StreamSession:
        if sess.status == "ended":
            return sess  # idempotent: worker callback and client /complete can both arrive
        charged = max(0, min(used, sess.allowed_seconds))  # never bill past the ticket
        user = s.get(User, sess.user_id)
        user.balance_seconds = max(0, user.balance_seconds - charged)
        sess.status, sess.charged_seconds, sess.ended_at = "ended", charged, int(time.time())
        s.commit()
        metrics.SECONDS_CHARGED.labels(sess.client or "android").inc(charged)
        return sess

    @app.post("/internal/sessions/{sid}/ended")
    async def ended(sid: str, request: Request, x_internal_signature: str = Header(...), s: Session = Depends(db)):
        raw = await request.body()
        if not hmac.compare_digest(internal_signature(settings.ticket_secret, raw), x_internal_signature):
            raise HTTPException(403, "bad signature")
        body = EndedBody.model_validate_json(raw)
        sess = s.get(StreamSession, sid)
        if sess is None:
            raise HTTPException(404, "no such session")
        sess = _charge(s, sess, body.used_seconds)
        return {"charged_seconds": sess.charged_seconds}

    @app.post("/v1/sessions/{sid}/complete")
    def complete(sid: str, user: User = Depends(current_user), s: Session = Depends(db)):
        sess = s.get(StreamSession, sid)
        if sess is None or sess.user_id != user.id:
            raise HTTPException(404, "no such session")
        # The client can't report usage (it could lie); if the worker never reported, charge 0.
        sess = _charge(s, sess, 0)
        return {"charged_seconds": sess.charged_seconds}

    def sweep_now() -> int:
        with SessionLocal() as s:
            return sweep_stale(s)

    app.state.sweep_stale = sweep_now
    return app


def app_factory() -> FastAPI:  # uvicorn app.main:app_factory --factory
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    return create_app()
