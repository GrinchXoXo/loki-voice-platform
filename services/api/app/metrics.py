from prometheus_client import Counter, Gauge

SESSIONS_ISSUED = Counter("loki_sessions_issued_total", "Session tickets issued", ["client"])
SESSIONS_REJECTED = Counter("loki_sessions_rejected_total", "Session starts refused", ["reason"])
SECONDS_CHARGED = Counter("loki_seconds_charged_total", "Streamed seconds billed", ["client"])
ACTIVE_SESSIONS = Gauge("loki_active_sessions", "Sessions issued and not yet ended")
WORKER_READY = Gauge("loki_worker_ready", "1 when the GPU worker reports ready")
