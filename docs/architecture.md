# Architecture

## Two planes

| | Control plane | Compute plane |
|---|---|---|
| Runs on | Oracle Cloud Always Free, Ampere A1 (arm64), 2 OCPU / 12 GB | AWS EC2 `g4dn.xlarge` (1× T4), eu-west-1 |
| Uptime | Always on | Only while a session needs it |
| Holds | Users, balances, sessions, payments, voice profiles index | Model weights, a per-voice profile cache |
| Secrets | Database, auth, payments, cloud controller key, ticket secret | Ticket secret only |
| Public ports | 80/443 (Caddy), 51820/udp (WireGuard) | **None** |

The split is the core decision ([ADR-0001](adr/0001-split-control-and-compute-planes.md)): the cheap, stateful,
always-on half is separated from the expensive, stateless, bursty half.

## Starting a session

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (app / OBS engine)
    participant E as Caddy edge
    participant A as API
    participant AWS as EC2 API
    participant W as GPU worker
    C->>E: POST /v1/sessions {voice_id}
    E->>A: forward (X-Loki-Client tag)
    A->>A: entitlement: balance > 0, no live session
    A->>AWS: DescribeInstances
    alt worker stopped
        A->>AWS: StartInstances
        A-->>C: 202 warming, Retry-After 5
        Note over W: boot ~40 s, load model,<br/>warm-up inference, /health = 200
        C->>A: POST /v1/sessions (retry)
    end
    A->>A: create session, allowed = balance
    A-->>C: 201 {ticket (HMAC), ws_url}
    C->>E: WSS /worker/ws
    E->>W: proxy over WireGuard (10.77.0.2)
    C->>W: hello {ticket}
    W->>W: verify signature + expiry, capacity, duplicate
    W-->>C: session_started {allowed_seconds}
    loop every 20 ms
        C->>W: audio frame
        W-->>C: converted frame
    end
    C--xW: hang up (or 4402 when allowance runs out)
    W->>A: POST /internal/sessions/{id}/ended {used_seconds} (signed, retried)
    A->>A: charge min(used, allowed), idempotent
```

## Worker lifecycle

```mermaid
stateDiagram-v2
    [*] --> Stopped
    Stopped --> Booting: StartInstances (first session request)
    Booting --> Warming: OS up, container starting
    Warming --> Ready: model loaded + warm-up inference
    Ready --> Live: ticket accepted
    Live --> Ready: last session ends
    Ready --> Stopping: API reaper (idle > 10 min)
    Ready --> Stopping: worker dead-man switch (idle > 15 min)
    Ready --> Stopping: CloudWatch idle alarm (backstop)
    Stopping --> Stopped
    note right of Stopping
      shutdown behaviour = stop
      (disk and weights survive)
    end note
```

The API never blocks on the instance: every request is answered immediately with the current state.

## Wire protocol (live link)

| Direction | Message |
|---|---|
| client → worker | text `{"type":"hello","ticket":"…"}` (first message, 5 s deadline) |
| worker → client | text `{"type":"session_started","allowed_seconds":N}` |
| both | binary audio frames, 20 ms each. Production: Opus 32 kb/s; reference: PCM s16le 16 kHz (640 B) |

Close codes are part of the public contract (`libs/loki_common/closecodes.py`):

| Code | Meaning | Client shows |
|---|---|---|
| 4401 | bad / expired ticket | "Sign in again" |
| 4402 | allowance used up | "You're out of minutes" |
| 4409 | second connection for one session | (silently drop the older one) |
| 4429 | worker at capacity | "Busy right now. Try again in a minute." |

## Latency budget (production, one T4)

| Stage | Typical |
|---|---|
| Mic capture + Opus encode on phone | 20–40 ms |
| Phone → edge → tunnel → worker | 40–120 ms (Nigeria ↔ eu-west-1) |
| Model window (chunk 1.6 s, step 480 ms) | ~800 ms at the worker |
| Return + jitter buffer + playout | 60–100 ms |

The window size is the main dial: a shorter window cuts delay but pushes real-time factor past 1 on a T4.
Measured: RTF 0.42 at the chosen window, ~2.4 GB VRAM per session.

## Clients

- **Android app**: plays converted audio into the call through the platform's call audio path; a one-time
  setup grants the needed permissions. Voice notes use the same live path.
- **OBS plugin**: a GPL C filter that talks to a closed local engine over a localhost socket with a token.
  OBS's audio clock drives timing: every input block gets an equal-length output block. **The filter outputs
  converted audio or silence, never the raw mic** (if the engine stops, the stream goes quiet).
- **Admin console**: React + TanStack on Cloudflare Pages; `/v1/admin/*` routes require a verified email in
  an allow-list, and every admin action is written to an audit log.
