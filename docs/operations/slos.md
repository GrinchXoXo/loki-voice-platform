# SLOs and alerts

| SLI | Objective (28 days) | Measured by |
|---|---|---|
| Session start success (201 within 120 s of first request, incl. cold start) | 99% | API logs: first `POST /v1/sessions` → 201 |
| Frame conversion on time (engine time < 20 ms) | 99.5% of frames | `loki_worker_convert_seconds` |
| Billing accuracy (sessions with a worker usage report) | 99.9% | sessions `ended` via callback ÷ all ended |
| API availability (`/health` 200) | 99.5% | external probe |

| Alert | Fires when | Severity |
|---|---|---|
| `WorkerConvertSlow` | p95 engine time > 15 ms for 5 min | page |
| `WorkerUpWithNoSessions` | GPU ready with no sessions for 30 min | page (cost) |
| `SessionsRejectedBusy` | 4429 closes sustained 15 min | ticket (capacity) |
| `BillingCallbackFailures` | sessions closed but nothing billed for 1 h | ticket |

Rules: `observability/prometheus/alerts.yml`. Dashboard: `observability/grafana/dashboards/loki-voice.json`.
