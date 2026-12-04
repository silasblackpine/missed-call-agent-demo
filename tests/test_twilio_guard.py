import asyncio

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from twilio.request_validator import RequestValidator

from app.main import twilio_validation_skippable, verified_form

URL = "https://demo.example.com/voice"
FORM = {"From": "+15555550100"}


def _request(signature: str = "bad") -> Request:
    async def receive():
        return {"type": "http.request", "body": b"From=%2B15555550100", "more_body": False}

    scope = {
        "type": "http",
        "method": "POST",
        "scheme": "https",
        "server": ("demo.example.com", 443),
        "path": "/voice",
        "query_string": b"",
        "headers": [
            (b"content-type", b"application/x-www-form-urlencoded"),
            (b"x-twilio-signature", signature.encode()),
        ],
    }
    return Request(scope, receive)


@pytest.mark.parametrize(
    "app_env, vercel_env, expected",
    [
        ("", "", False),
        ("production", "", False),
        ("development", "", True),
        ("test", "", True),
        ("test", "preview", False),
        ("development", "production", False),
    ],
)
def test_skip_only_in_local_dev(monkeypatch, app_env, vercel_env, expected):
    monkeypatch.setenv("SKIP_TWILIO_VALIDATION", "true")
    monkeypatch.setenv("APP_ENV", app_env)
    monkeypatch.setenv("VERCEL_ENV", vercel_env)
    assert twilio_validation_skippable() is expected


def test_empty_token_rejects_everything(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(verified_form(_request()))
    assert exc.value.status_code == 503


def test_bad_signature_rejected():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(verified_form(_request("bad")))
    assert exc.value.status_code == 403


def test_valid_signature_accepted():
    sig = RequestValidator("test_token").compute_signature(URL, FORM)
    assert asyncio.run(verified_form(_request(sig))) == FORM
