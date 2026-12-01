# ADR-0004: On-demand GPU with layered autostop

- Status: accepted

## Context
A forgotten running T4 costs ~$430/month. Any single autostop mechanism can fail (API crash, worker hang,
tunnel down).

## Decision
Five independent layers, any one of which stops the bill:
1. API reaper: `StopInstances` after `WORKER_IDLE_STOP_SECONDS` (600) with no live session.
2. Worker dead-man switch: powers itself off after its own idle timeout (900), even if the API is gone.
3. `instance_initiated_shutdown_behavior = "stop"`: a poweroff stops, never terminates (weights survive).
4. CloudWatch alarm: max CPU < 3% for 30 min → EC2 stop action.
5. AWS Budget alerts at 80% / 100%.

Plus a Prometheus alert `WorkerUpWithNoSessions` for humans.

## Consequences
Cold starts on the first call after a quiet period. Accepted; the product shows a connecting state.

## Rejected
- Spot instances: a reclaimed GPU mid-call is worse than a cold start.
- Serverless GPU for voice: per-request cold starts don't fit a 20 ms streaming loop holding state for minutes
  (the sister Face platform makes the opposite choice for a different workload).
- RunPod: in testing, a stopped pod could fail to restart (host reassigned).
