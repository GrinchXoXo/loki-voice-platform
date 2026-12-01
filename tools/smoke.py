"""End-to-end smoke test against a running stack (docker compose up).

Starts a session as the seeded demo user, handles the 202 warm-up loop, streams 3 s of a
220 Hz tone through the worker and checks every frame comes back converted.

    python tools/smoke.py [--base http://localhost:8080]
"""

import argparse
import asyncio
import json
import math
import struct
import sys
import time

import httpx
from websockets.asyncio.client import connect

FRAME = 320  # 20 ms @ 16 kHz


async def main(base: str) -> int:
    hdr = {"X-Demo-User": "demo", "X-Loki-Client": "web"}
    async with httpx.AsyncClient(base_url=base, timeout=10, trust_env=False) as c:
        t0 = time.monotonic()
        while True:
            r = await c.post("/v1/sessions", json={"voice_id": "demo-voice"}, headers=hdr)
            if r.status_code != 202:
                break
            print("worker warming, retrying…")
            await asyncio.sleep(int(r.headers.get("Retry-After", "5")))
        r.raise_for_status()
        s = r.json()
        print(f"ticket issued in {time.monotonic() - t0:.2f}s, session {s['session_id']}")
        tone = struct.pack(f"<{FRAME}h", *(int(9000 * math.sin(2 * math.pi * 220 * i / 16000)) for i in range(FRAME)))
        changed = 0
        async with connect(s["ws_url"]) as ws:
            await ws.send(json.dumps({"type": "hello", "ticket": s["ticket"]}))
            print("worker:", await ws.recv())
            t1 = time.monotonic()
            for _ in range(150):
                await ws.send(tone)
                changed += (await ws.recv()) != tone
            rtt = (time.monotonic() - t1) / 150 * 1000
        await asyncio.sleep(1)
        me = (await c.get("/v1/me", headers=hdr)).json()
        print(f"{changed}/150 frames converted, mean round trip {rtt:.1f} ms, balance now {me['balance_seconds']} s")
        return 0 if changed == 150 else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8080")
    sys.exit(asyncio.run(main(ap.parse_args().base)))
