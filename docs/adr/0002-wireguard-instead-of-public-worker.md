# ADR-0002: The worker has no public ports; it dials out over WireGuard

- Status: accepted

## Context
The client needs a WebSocket to the GPU. Exposing the worker means TLS certificates on a box whose IP changes
on every start, a public attack surface on the most expensive machine, and DNS updates on boot.

## Options
1. Public worker with its own TLS + dynamic DNS.
2. AWS ALB / API Gateway in front of the worker (~$18+/month fixed).
3. **Worker joins a WireGuard tunnel to the control plane; Caddy proxies `/worker/*` through it.**

## Decision
Option 3. The worker's security group has zero ingress rules. It initiates the tunnel (`PersistentKeepalive 25`)
so NAT and changing IPs don't matter. One certificate, on the control plane.

## Consequences
- Extra hop (~1–3 ms) through the control plane; acceptable against a ~800 ms model window.
- The control plane's bandwidth carries all audio (~32 kb/s per direction per call with Opus; trivial).
- Key exchange is a manual step on first boot (public keys only); documented in the runbook.
