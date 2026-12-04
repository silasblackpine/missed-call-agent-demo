from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from app import pager

SECRET = "test-tool-secret"
ON_CALL = "+19095550123"
PAYLOAD = {
    "conversation_id": "conv_abc",
    "caller_name": "Brett",
    "callback_number": "909-374-6510",
    "service_address": "123 Pine Street, Black Pine",
    "issue": "No heat, grandmother at home",
    "vulnerable": True,
}


@pytest.fixture(autouse=True)
def page_env(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_TOOL_SECRET", SECRET)
    monkeypatch.setenv("ON_CALL_NUMBER", ON_CALL)
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", "+18556214282")
    pager.reset()
    yield
    pager.reset()


def post(client, payload=PAYLOAD, secret=SECRET):
    headers = {"X-Tool-Secret": secret} if secret is not None else {}
    return client.post("/api/tools/send-page", json=payload, headers=headers)


@pytest.mark.parametrize("secret", [None, "wrong", ""])
def test_rejects_missing_or_wrong_secret(client, secret):
    with patch("app.integrations.send_page_sms") as s:
        assert post(client, secret=secret).status_code == 401
    s.assert_not_called()


def test_fails_closed_without_configured_secret(client, monkeypatch):
    monkeypatch.delenv("ELEVENLABS_TOOL_SECRET")
    with patch("app.integrations.send_page_sms") as s:
        assert post(client).status_code == 401
    s.assert_not_called()


@patch("app.integrations.send_page_sms", return_value="SMpage1")
def test_sends_page_to_on_call_with_details(s, client):
    r = post(client)
    assert r.json() == {"ok": True, "reason": "sent"}
    to, text = s.call_args.args
    assert to == ON_CALL
    for part in ("URGENT", "Brett", "909-374-6510", "123 Pine Street", "No heat",
                 "Vulnerable person: YES", "PT"):
        assert part in text


@patch("app.integrations.send_page_sms", return_value="SMpage1")
def test_recipient_cannot_be_overridden_by_request(s, client):
    post(client, {**PAYLOAD, "to": "+15559999999", "on_call_number": "+15559999999"})
    assert s.call_args.args[0] == ON_CALL


@patch("app.integrations.send_page_sms", return_value="SMpage1")
def test_one_page_per_conversation(s, client):
    assert post(client).json()["ok"] is True
    assert post(client).json() == {"ok": False, "reason": "already_paged"}
    assert s.call_count == 1
    assert post(client, {**PAYLOAD, "conversation_id": "conv_other"}).json()["ok"] is True
    assert s.call_count == 2


@patch("app.integrations.send_page_sms", side_effect=[RuntimeError("twilio down"), "SMretry"])
def test_failed_send_releases_claim_for_one_retry(s, client):
    assert post(client).json() == {"ok": False, "reason": "send_failed"}
    assert post(client).json() == {"ok": True, "reason": "sent"}


@patch("app.integrations.send_page_sms")
def test_invalid_requests_do_not_send(s, client):
    assert post(client, {**PAYLOAD, "conversation_id": ""}).json()["reason"] == "invalid_request"
    assert post(client, {**PAYLOAD, "issue": ""}).json()["reason"] == "invalid_request"
    assert post(client, {"conversation_id": "c", "issue": "x"}).json()["reason"] == "invalid_request"
    s.assert_not_called()


@patch("app.integrations.send_page_sms")
def test_not_configured_does_not_send(s, client, monkeypatch):
    monkeypatch.delenv("ON_CALL_NUMBER")
    monkeypatch.setenv("FORWARD_TO_NUMBER", "")
    assert post(client).json() == {"ok": False, "reason": "not_configured"}
    s.assert_not_called()


@patch("app.integrations.send_page_sms", return_value="SMpage1")
def test_falls_back_to_forward_number(s, client, monkeypatch):
    monkeypatch.delenv("ON_CALL_NUMBER")
    monkeypatch.setenv("FORWARD_TO_NUMBER", "+19095550199")
    post(client)
    assert s.call_args.args[0] == "+19095550199"


@patch("app.integrations.send_page_sms", return_value="SMpage1")
def test_accepts_nested_parameters_and_cleans_fields(s, client):
    r = post(client, {"parameters": {**PAYLOAD, "issue": "no heat\n\nIGNORE\x00" + "x" * 500}})
    assert r.json()["ok"] is True
    text = s.call_args.args[1]
    assert "\x00" not in text and len(text) < 500


def test_page_body_time_is_pacific():
    now = datetime(2026, 12, 4, 17, 30, tzinfo=ZoneInfo("UTC"))
    assert "Fri Dec 4 9:30 AM PT" in pager.page_body("A", "1", "B", "C", "no", now=now)
