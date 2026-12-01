import time

import pytest

from loki_common import Ticket, TicketError, sign_ticket, verify_ticket

K = b"k" * 32


def t(exp_in=60):
    return Ticket("sid", "uid", "vid", 300, int(time.time()) + exp_in)


def test_round_trip():
    assert verify_ticket(sign_ticket(t(), K), K) == t()


def test_tamper_detected():
    token = sign_ticket(t(), K)
    body, mac = token.split(".")
    forged = sign_ticket(Ticket("sid", "uid", "vid", 99999, t().exp), b"z" * 32).split(".")[0]
    with pytest.raises(TicketError):
        verify_ticket(f"{forged}.{mac}", K)


def test_wrong_key():
    with pytest.raises(TicketError):
        verify_ticket(sign_ticket(t(), K), b"q" * 32)


def test_expired():
    with pytest.raises(TicketError, match="expired"):
        verify_ticket(sign_ticket(t(-1), K), K)


def test_short_secret_refused():
    with pytest.raises(TicketError):
        sign_ticket(t(), b"short")
