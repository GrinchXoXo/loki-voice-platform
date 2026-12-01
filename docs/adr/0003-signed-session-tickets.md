# ADR-0003: Stateless HMAC session tickets

- Status: accepted

## Context
The worker must decide, per connection, whether to serve and for how long, without database access
(least privilege, and the DB is on the other side of the ocean).

## Decision
The API issues `base64url(payload).base64url(HMAC-SHA256)` with `session_id, user_id, voice_id,
allowed_seconds, exp`. The worker verifies the MAC and expiry, counts frames, and closes with `4402` at the cap.
Billing callbacks use the same secret with an `internal:` prefix (domain separation).

## Why not JWT
No library needed on either side, no algorithm-confusion class of bugs, and the payload is ours alone.

## Consequences
- Secret rotation requires restarting both planes (tickets live 60 s, so the window is tiny).
- `allowed_seconds` is fixed at issue time; topping up mid-call takes effect on the next session.
