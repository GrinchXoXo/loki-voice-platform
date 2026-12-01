# ADR-0001: Split control and compute planes

- Status: accepted
- Date: 2026-11-04

## Context
The first deployment was a single GPU instance running everything: API, database, model. It cost ~$400/month
whether anyone was talking or not, and every API deploy risked the live model process.

## Decision
Run the stateful, cheap, always-needed parts (edge, API, database, payments, auth) on an always-free ARM VM.
Run only the model on a GPU instance that is started on demand. Connect them over WireGuard.

## Consequences
- Idle cost drops to the GPU disk (~$6/month).
- First call after idle waits for boot + warm-up (~60–90 s). Clients show "Connecting…" and poll on `202`.
- The worker becomes stateless and replaceable; scaling out is adding peers.
- Two architectures (arm64 control, amd64 worker) → multi-arch image builds.
