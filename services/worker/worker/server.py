"""Live conversion worker.

Protocol (one WebSocket per session):
  client -> {"type":"hello","ticket":"<signed>"}          (text, first message)
  worker -> {"type":"session_started","allowed_seconds":N} (text)
  client <-> binary frames: 20 ms mono PCM s16le @ 16 kHz, converted in order
  worker closes with 4401 bad ticket | 4402 out of minutes | 4409 duplicate | 4429 busy

On close the worker reports usage to the control plane over the private tunnel. The
worker holds no database credentials and cannot grant minutes.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
from http import HTTPStatus

import httpx
import numpy as np
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from websockets.asyncio.server import ServerConnection, serve
from websockets.datastructures import Headers
from websockets.http11 import Request, Response

from loki_common import CloseCode, TicketError, verify_ticket
from loki_common.framing import FRAME_BYTES, FRAME_MS

from .engine import Engine, RingModEngine

log = logging.getLogger("loki.worker")
LIVE = Gauge("loki_worker_live_sessions", "Sessions streaming now")
FRAMES = Counter("loki_worker_frames_total", "Frames converted")
CLOSES = Counter("loki_worker_closes_total", "Sessions closed", ["code"])
LATENCY = Histogram(
    "loki_worker_convert_seconds", "Engine time per frame", buckets=(0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1)
)


class Worker:
    def __init__(
        self,
        secret: bytes,
        engine: Engine,
        max_sessions: int = 1,
        report_url: str | None = None,
        idle_exit_s: float = 0,
        idle_exit_cmd: str = "",
    ):
        self.secret, self.engine, self.max_sessions = secret, engine, max_sessions
        self.report_url, self.idle_exit_s, self.idle_exit_cmd = report_url, idle_exit_s, idle_exit_cmd
        self.live: set[str] = set()
        self.ready = False
        self.reports: list[tuple[str, int]] = []
        self._last_activity = time.monotonic()

    def warm_up(self):
        self.engine.warm_up()
        self.ready = True

    async def http(self, conn: ServerConnection, request: Request) -> Response | None:
        if request.path == "/health":
            ok = self.ready
            body = json.dumps({"ready": ok, "live": len(self.live), "capacity": self.max_sessions}).encode()
            return Response(
                HTTPStatus.OK if ok else HTTPStatus.SERVICE_UNAVAILABLE,
                "",
                Headers([("Content-Type", "application/json")]),
                body,
            )
        if request.path == "/metrics":
            return Response(HTTPStatus.OK, "", Headers([("Content-Type", CONTENT_TYPE_LATEST)]), generate_latest())
        if request.path != "/ws":
            return conn.respond(HTTPStatus.NOT_FOUND, "not found\n")
        return None

    async def _close(self, ws: ServerConnection, code: CloseCode, reason: str):
        CLOSES.labels(str(int(code))).inc()
        await ws.close(int(code), reason)

    async def handle(self, ws: ServerConnection):
        try:
            hello = json.loads(await asyncio.wait_for(ws.recv(), 5))
            ticket = verify_ticket(str(hello.get("ticket", "")), self.secret)
        except (TimeoutError, TicketError, ValueError, TypeError):
            return await self._close(ws, CloseCode.BAD_TICKET, "bad ticket")
        if ticket.session_id in self.live:
            return await self._close(ws, CloseCode.DUPLICATE, "session already connected")
        if len(self.live) >= self.max_sessions:
            return await self._close(ws, CloseCode.BUSY, "busy")
        self.live.add(ticket.session_id)
        LIVE.set(len(self.live))
        stream = self.engine.open(ticket.voice_id)
        budget_frames = ticket.allowed_seconds * 1000 // FRAME_MS
        frames = 0
        try:
            await ws.send(json.dumps({"type": "session_started", "allowed_seconds": ticket.allowed_seconds}))
            async for msg in ws:
                if isinstance(msg, str) or len(msg) != FRAME_BYTES:
                    continue  # control messages / malformed frames are ignored, not fatal
                if frames >= budget_frames:
                    await self._close(ws, CloseCode.OUT_OF_MINUTES, "out of minutes")
                    break
                t0 = time.perf_counter()
                x = np.frombuffer(msg, "<i2").astype(np.float32) / 32768.0
                y = stream.convert(x)
                out = np.clip(np.round(y * 32767), -32768, 32767).astype("<i2").tobytes()
                LATENCY.observe(time.perf_counter() - t0)
                FRAMES.inc()
                frames += 1
                await ws.send(out)
        finally:
            self.live.discard(ticket.session_id)
            LIVE.set(len(self.live))
            self._last_activity = time.monotonic()
            await self.report(ticket.session_id, frames * FRAME_MS // 1000)

    async def report(self, sid: str, used_seconds: int):
        self.reports.append((sid, used_seconds))
        if not self.report_url:
            return
        body = json.dumps({"used_seconds": used_seconds}).encode()
        sig = hmac.new(self.secret, b"internal:" + body, hashlib.sha256).hexdigest()
        url = f"{self.report_url}/internal/sessions/{sid}/ended"
        async with httpx.AsyncClient(timeout=5) as c:
            for attempt in range(5):  # the control plane may be restarting; billing must not be lost
                try:
                    r = await c.post(
                        url, content=body, headers={"X-Internal-Signature": sig, "Content-Type": "application/json"}
                    )
                    if r.status_code < 500:
                        return
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(2**attempt)
        log.error("usage report for %s failed after retries; the API sweeper will settle it", sid)

    async def idle_watch(self):
        """Dead-man switch: power the GPU box off if nobody streams for idle_exit_s."""
        while self.idle_exit_s > 0:
            await asyncio.sleep(10)
            if not self.live and time.monotonic() - self._last_activity > self.idle_exit_s:
                log.warning("idle for %ss, running idle exit", self.idle_exit_s)
                proc = await asyncio.create_subprocess_shell(self.idle_exit_cmd or "true")
                await proc.wait()
                return


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    w = Worker(
        secret=os.environ["TICKET_SECRET"].encode(),
        engine=RingModEngine(),
        max_sessions=int(os.getenv("WORKER_MAX_SESSIONS", "1")),
        report_url=os.getenv("API_INTERNAL_URL"),
        idle_exit_s=float(os.getenv("WORKER_IDLE_EXIT_SECONDS", "0")),
        idle_exit_cmd=os.getenv("WORKER_IDLE_EXIT_CMD", ""),
    )
    await asyncio.to_thread(w.warm_up)
    async with serve(w.handle, "0.0.0.0", int(os.getenv("PORT", "8765")), process_request=w.http, max_size=2**16):
        log.info("worker ready")
        await asyncio.gather(w.idle_watch(), asyncio.Future())


if __name__ == "__main__":
    asyncio.run(main())
