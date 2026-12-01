import json

import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import User
from app.main import create_app, internal_signature
from loki_common import verify_ticket

SECRET = b"x" * 32


class FakeWorker:
    def __init__(self, state="ready"):
        self._state, self.stopped = state, False

    def state(self):
        return self._state

    def ensure_started(self):
        if self._state == "stopped":
            self._state = "warming"
        return self._state

    def stop(self):
        self.stopped = True


@pytest.fixture
def make(tmp_path):
    def _make(worker_state="ready", balance=600):
        s = config.Settings(
            database_url=f"sqlite:///{tmp_path}/t.db",
            ticket_secret=SECRET,
            public_ws_url="ws://w/ws",
            worker_controller="local",
            worker_health_url="",
            aws_instance_id="",
            idle_stop_seconds=600,
            ticket_ttl_seconds=60,
            demo_seed=False,
        )
        worker = FakeWorker(worker_state)
        app = create_app(s, worker)
        c = TestClient(app)
        with c:
            pass
        from app.db import make_sessionmaker

        with make_sessionmaker(s.database_url)() as db:
            db.add(User(id="u1", balance_seconds=balance))
            db.commit()
        return c, worker

    return _make


H = {"X-Demo-User": "u1"}


def test_health(make):
    c, _ = make()
    assert c.get("/health").json()["ok"] is True


def test_start_issues_signed_ticket_capped_at_balance(make):
    c, _ = make(balance=120)
    r = c.post("/v1/sessions", json={"voice_id": "v1"}, headers={**H, "X-Loki-Client": "obs"})
    assert r.status_code == 201
    t = verify_ticket(r.json()["ticket"], SECRET)
    assert t.allowed_seconds == 120 and t.voice_id == "v1"


def test_cold_worker_answers_202_and_starts_it(make):
    c, w = make(worker_state="stopped")
    r = c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H)
    assert r.status_code == 202 and r.headers["Retry-After"] == "5"
    assert w.state() == "warming"


def test_one_live_session_per_user(make):
    c, _ = make()
    assert c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).status_code == 201
    assert c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).status_code == 409


def test_out_of_minutes(make):
    c, _ = make(balance=0)
    assert c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).status_code == 402


def test_worker_callback_bills_capped_and_idempotent(make):
    c, _ = make(balance=100)
    sid = c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).json()["session_id"]
    body = json.dumps({"used_seconds": 500}).encode()
    hdr = {"X-Internal-Signature": internal_signature(SECRET, body), "Content-Type": "application/json"}
    assert c.post(f"/internal/sessions/{sid}/ended", content=body, headers=hdr).json()["charged_seconds"] == 100
    assert c.post(f"/internal/sessions/{sid}/ended", content=body, headers=hdr).json()["charged_seconds"] == 100
    assert c.get("/v1/me", headers=H).json()["balance_seconds"] == 0


def test_forged_callback_rejected(make):
    c, _ = make()
    sid = c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).json()["session_id"]
    r = c.post(f"/internal/sessions/{sid}/ended", content=b'{"used_seconds":1}', headers={"X-Internal-Signature": "00"})
    assert r.status_code == 403


def test_client_complete_without_worker_report_charges_zero(make):
    c, _ = make(balance=100)
    sid = c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).json()["session_id"]
    assert c.post(f"/v1/sessions/{sid}/complete", headers=H).json()["charged_seconds"] == 0
    assert c.get("/v1/me", headers=H).json()["balance_seconds"] == 100


def test_metrics_exposed(make):
    c, _ = make()
    c.post("/v1/sessions", json={"voice_id": "v1"}, headers={**H, "X-Loki-Client": "obs"})
    assert 'loki_sessions_issued_total{client="obs"}' in c.get("/metrics").text


def test_sweeper_settles_abandoned_sessions_at_zero(make, monkeypatch):
    c, _ = make(balance=100)
    sid = c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).json()["session_id"]
    import app.main as m

    monkeypatch.setattr(m.time, "time", lambda: 10**10)
    assert c.app.state.sweep_stale() == 1
    assert c.get("/v1/me", headers=H).json()["balance_seconds"] == 100
    assert c.post("/v1/sessions", json={"voice_id": "v1"}, headers=H).status_code == 201
    assert sid
