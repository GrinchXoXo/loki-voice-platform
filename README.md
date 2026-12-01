<div align="center">

# Loki Voice Platform

**The infrastructure behind a real-time voice-conversion product:
an always-free control plane, a GPU that exists only while someone is talking,
and billing that can't be fooled by a crashed client.**

[![CI](https://github.com/GrinchXoXo/loki-voice-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/GrinchXoXo/loki-voice-platform/actions/workflows/ci.yml)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![Docker](https://img.shields.io/badge/runtime-Docker-2496ED)
![Python](https://img.shields.io/badge/python-3.12-3776AB)
![License](https://img.shields.io/badge/license-MIT-black)

<img src="docs/diagrams/architecture.svg" alt="Animated architecture: clients stream over WSS to a Caddy edge on an Oracle Always Free VM; audio crosses a WireGuard tunnel to an on-demand AWS GPU worker that lights up only while a call is live." width="100%">

</div>

## What this is

Loki turns your voice into another voice live: on Telegram and WhatsApp calls from an
Android phone, and on stream through an OBS plugin. It also turns typed text into voice notes in your Loki voice. The product code (models, apps) is closed.
**This repo is the platform around it**, rebuilt in the open with the proprietary parts replaced by stubs
so every piece runs, tests and deploys on its own:

| Proprietary in production | Stand-in here |
|---|---|
| Zero-shot voice-conversion model on a T4 | `RingModEngine`: a ring-modulator "robot voice" with the same streaming contract |
| Android app, OBS plugin, desktop engine | `tools/smoke.py`: a client that speaks the same wire protocol |
| Firebase ID-token auth | `X-Demo-User` header (marked at the one place it's checked) |
| Payment provider checkout + webhooks | Seeded balance; the ledger and session billing are real |

Everything else (tickets, capacity control, worker lifecycle, billing, edge, tunnel, Terraform, CI,
observability) is the real design.

## What users touch

<img src="docs/diagrams/clients.svg" alt="Three client lanes: the Android app for calls and voice notes, the OBS plugin with a local engine, and typed voice notes generated on a serverless GPU." width="100%">

| | |
|---|---|
| **Android app** (Kotlin, Compose) | Live conversion into WhatsApp/Telegram calls and voice notes; anti-aliased resampling, Opus link, lag-capped jitter buffer, the real mic never leaks. |
| **OBS plugin** (C) + local engine (Python) | An audio filter on the mic source; OBS-clocked loopback bridge, mute until live, de-clicked joins, add-a-voice from the PC, built on GitHub Actions. |
| **Typed voice notes** | Async jobs on a scale-to-zero GPU (Modal), signed jobs and callbacks, presigned storage, credits held then charged only on success. |
| **Admin console** (React) | Users, sessions, money and GPUs split by product; data exports for legal requests; full audit log. |

More in [docs/clients.md](docs/clients.md), with console screenshots.

<img src="docs/screenshots/admin-overview.png" alt="Admin console overview (demo data): sessions on air, GPU status and revenue split by product." width="100%">

## The problems it solves

**1. GPUs are expensive; calls are bursty.** A T4 costs about $0.59/h on demand and a small user base talks
for minutes a day. So the control plane runs on Oracle's Always Free Ampere VM (2 OCPU / 12 GB, $0),
and the GPU worker is **stopped** until a session needs it. The API answers `202 warming` while the instance
boots and the model warms; the app shows "Connecting…" and polls. Five independent layers can stop the box
([ADR-0004](docs/adr/0004-on-demand-gpu-with-layered-autostop.md)).

**2. A worker that holds no secrets can't be abused.** The worker has **zero inbound ports**: it dials out to
the control plane over WireGuard, and Caddy proxies WSS through the tunnel. It never sees the database. It
only verifies an HMAC-signed ticket that says *who*, *which voice*, and *for how many seconds*
([ADR-0003](docs/adr/0003-signed-session-tickets.md)).

**3. Billing must survive crashes.** Usage is reported by the worker (not the client, which could lie), with
retries; charges are capped at the ticket's allowance and are idempotent, so the worker callback and the
client's `/complete` can both arrive in any order. A client that never streamed is charged zero.

**4. One GPU, one call.** Real-time factor on a T4 is ~0.42 for one stream; two streams pushes it past 1.0 and
both calls stutter. The worker enforces `WORKER_MAX_SESSIONS` and closes extras with `4429 busy`, which the
clients turn into "Busy right now, try again in a minute." Alerts fire when that starts happening.

**5. Know which product pays the bills.** Every request carries `X-Loki-Client` (android / obs / desktop / web);
sessions and payments are tagged so the admin console splits users and revenue per product.

## Run it in two minutes

```bash
cp .env.example .env && echo "TICKET_SECRET=$(openssl rand -hex 32)" > .env
docker compose up -d --build --wait
python tools/smoke.py
# ticket issued in 0.09s, session 620b8c58-…
# worker: {"type": "session_started", "allowed_seconds": 600}
# 150/150 frames converted, mean round trip 0.3 ms, balance now 597 s
docker compose --profile observability up -d   # Prometheus :9090, Grafana :3000
```

Unit tests without Docker: `make install test`.

## Repository map

```
libs/loki_common/      signed tickets, close codes, audio framing (shared contract)
services/api/          control plane: FastAPI, Postgres, worker controller (EC2 / local), billing, metrics
services/worker/       compute plane: WebSocket server, capacity, allowance, usage reporting, dead-man switch
deploy/                Caddy (prod + local), WireGuard hub template, rollout script with health-gated rollback
infra/terraform/       modules: oci-control-plane, aws-gpu-worker, cloudflare-pages; envs/prod
observability/         Prometheus scrape + alert rules, Grafana dashboard (provisioned)
.github/workflows/     CI (lint, tests, image build + Trivy, compose e2e, terraform validate/tflint/checkov, gitleaks),
                       signed multi-arch releases to GHCR, approval-gated deploy
docs/                  architecture, infrastructure & cost, security, runbook, SLOs, ADRs
```

## Stack

| Layer | Choice | Why |
|---|---|---|
| Edge | Caddy 2 | Automatic TLS, WebSocket proxying, one-file config |
| Control plane | Python 3.12, FastAPI, SQLAlchemy, PostgreSQL 16 | Fast to change, typed, boring database |
| Compute plane | `websockets`, NumPy, CUDA (prod) | Thin, async, no framework in the hot path |
| Private network | WireGuard | Worker needs no public ports; 1 RTT handshake; kernel-fast |
| Clouds | Oracle Cloud Always Free (arm64), AWS EC2 g4dn (amd64), Cloudflare Pages | $0 always-on + pay-per-second GPU |
| IaC | Terraform (OCI, AWS, Cloudflare providers) | One plan across three clouds |
| CI/CD | GitHub Actions, GHCR, Buildx (multi-arch), SBOM + provenance attestations | Reproducible, signed images |
| Observability | Prometheus, Grafana, structured JSON logs | Latency per frame is *the* product metric |
| Security | gitleaks, Trivy, Checkov, Dependabot, IMDSv2, least-privilege IAM | Shift-left, then defence in depth |

## Documentation

- [Architecture](docs/architecture.md): components, session sequence, worker state machine, wire protocol
- [Clients](docs/clients.md): Android app, OBS plugin + engine, typed voice notes, admin console
- [Infrastructure & cost](docs/infrastructure.md): what runs where and what it costs per call-hour
- [Security](docs/security.md): threat model and controls
- [Runbook](docs/operations/runbook.md): first deploy, WireGuard keys, rollouts, incidents
- [SLOs & alerts](docs/operations/slos.md)
- Decisions: [ADR index](docs/adr/README.md)

## About

Built by **Godyes Oshodin**, founder and sole engineer of Loki, as the public half of a product that runs
in production. Sister repo: [Loki Face Platform](https://github.com/GrinchXoXo/loki-face-platform), serverless GPU for
live face transformation.

MIT licensed. The Loki name and product are not covered by the licence.
