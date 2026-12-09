"""Inbound STOP/START when the opt-out store can't be reached (e.g. a paused DB)."""
import logging

import pytest

from app import optout
from tests.test_app import signed_post

N = "+15551234567"


class DownStore:
    def _fail(self, *_a, **_k):
        raise RuntimeError("database unreachable")

    block = unblock = is_blocked = _fail


@pytest.fixture
def db_down(monkeypatch):
    monkeypatch.setattr(optout, "_store", DownStore())


@pytest.mark.parametrize("kw", ["STOP", "stop.", "UNSUBSCRIBE"])
def test_stop_with_db_down_returns_200_and_logs_loudly(client, db_down, caplog, kw):
    with caplog.at_level(logging.ERROR):
        r = signed_post(client, "/api/sms", {"From": N, "Body": kw})
    assert r.status_code == 200
    assert "<Message>" not in r.text
    crit = [rec for rec in caplog.records if rec.levelno == logging.CRITICAL]
    assert crit and "OPT-OUT NOT SAVED" in crit[0].getMessage()
    assert "...4567" in crit[0].getMessage()
    assert N not in caplog.text  # only the last four digits are logged


def test_start_with_db_down_returns_200_and_stays_blocked(client, db_down, caplog):
    with caplog.at_level(logging.ERROR):
        r = signed_post(client, "/api/sms", {"From": N, "Body": "START"})
    assert r.status_code == 200
    assert "opt-in not saved" in caplog.text
    assert N not in caplog.text
    assert optout.is_blocked(N) is True  # still fails closed while the store is down


def test_help_with_db_down_still_answers(client, db_down):
    r = signed_post(client, "/api/sms", {"From": N, "Body": "HELP"})
    assert r.status_code == 200
    assert "<Message>" in r.text
