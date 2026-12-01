import asyncio
import json
import time

import numpy as np
import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from loki_common import Ticket, sign_ticket
from loki_common.framing import FRAME_BYTES
from worker.engine import RingModEngine
from worker.server import Worker

SECRET = b"s" * 32


def ticket(sid="s1", allowed=60, exp_in=60):
    return sign_ticket(Ticket(sid, "u1", "v1", allowed, int(time.time()) + exp_in), SECRET)


@pytest.fixture
async def worker():
    w = Worker(SECRET, RingModEngine(), max_sessions=1)
    w.warm_up()
    async with serve(w.handle, "127.0.0.1", 0, process_request=w.http) as srv:
        port = srv.sockets[0].getsockname()[1]
        yield w, f"ws://127.0.0.1:{port}/ws"


def tone():
    t = np.arange(FRAME_BYTES // 2) / 16000
    return (np.sin(2 * np.pi * 220 * t) * 12000).astype("<i2").tobytes()


async def test_converts_frames_and_reports_usage(worker):
    w, url = worker
    async with connect(url) as ws:
        await ws.send(json.dumps({"type": "hello", "ticket": ticket()}))
        assert json.loads(await ws.recv())["type"] == "session_started"
        frame = tone()
        for _ in range(60):
            await ws.send(frame)
            out = await ws.recv()
            assert len(out) == FRAME_BYTES and out != frame
    await asyncio.sleep(0.1)
    assert w.reports == [("s1", 1)]  # 60 x 20 ms = 1.2 s -> 1 s


async def test_bad_ticket_closes_4401(worker):
    _, url = worker
    async with connect(url) as ws:
        await ws.send(json.dumps({"type": "hello", "ticket": "nope.nope"}))
        with pytest.raises(ConnectionClosed) as e:
            await ws.recv()
    assert e.value.rcvd.code == 4401


async def test_expired_ticket_closes_4401(worker):
    _, url = worker
    async with connect(url) as ws:
        await ws.send(json.dumps({"type": "hello", "ticket": ticket(exp_in=-1)}))
        with pytest.raises(ConnectionClosed) as e:
            await ws.recv()
    assert e.value.rcvd.code == 4401


async def test_capacity_closes_4429(worker):
    _, url = worker
    async with connect(url) as a:
        await a.send(json.dumps({"type": "hello", "ticket": ticket("a")}))
        await a.recv()
        async with connect(url) as b:
            await b.send(json.dumps({"type": "hello", "ticket": ticket("b")}))
            with pytest.raises(ConnectionClosed) as e:
                await b.recv()
    assert e.value.rcvd.code == 4429


async def test_allowance_enforced_4402(worker):
    _, url = worker
    async with connect(url) as ws:
        await ws.send(json.dumps({"type": "hello", "ticket": ticket(allowed=1)}))
        await ws.recv()
        with pytest.raises(ConnectionClosed) as e:
            for _ in range(60):
                await ws.send(tone())
                await ws.recv()
    assert e.value.rcvd.code == 4402


async def test_health_reports_ready(worker):
    import httpx

    _, url = worker
    async with httpx.AsyncClient(trust_env=False) as c:
        r = await c.get(url.replace("ws://", "http://").replace("/ws", "/health"))
    assert r.status_code == 200 and r.json()["capacity"] == 1
