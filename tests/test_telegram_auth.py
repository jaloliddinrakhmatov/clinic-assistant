import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from fastapi import HTTPException

from app.telegram_auth import verify_init_data

TOKEN = "123456:TEST-TOKEN"


def signed_init_data(token: str, auth_date: int, user_id: int = 42, **extra) -> str:
    """Build initData the way Telegram does, signed with the bot token."""
    fields = {
        "auth_date": str(auth_date),
        "query_id": "AAH-test",
        "user": json.dumps({"id": user_id, "first_name": "Aziza"}, separators=(",", ":")),
        **extra,
    }
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture(autouse=True)
def bot_token(settings, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", TOKEN)


def test_valid_init_data_is_accepted():
    now = int(time.time())
    data = verify_init_data(signed_init_data(TOKEN, now, start_param="ig_story"))
    assert data.user.id == 42
    assert data.start_param == "ig_story"


def test_init_data_signed_with_another_token_is_rejected():
    with pytest.raises(HTTPException) as exc:
        verify_init_data(signed_init_data("999:OTHER", int(time.time())))
    assert exc.value.status_code == 401


def test_tampered_user_is_rejected():
    original = signed_init_data(TOKEN, int(time.time()), user_id=42)
    tampered = original.replace("%22id%22%3A42", "%22id%22%3A7")
    assert tampered != original
    with pytest.raises(HTTPException):
        verify_init_data(tampered)


def test_old_init_data_is_rejected():
    two_days_ago = int(time.time()) - 2 * 24 * 3600
    with pytest.raises(HTTPException) as exc:
        verify_init_data(signed_init_data(TOKEN, two_days_ago))
    assert "expired" in exc.value.detail


def test_api_requires_init_data_outside_dev_mode(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "dev_allow_browser", False)
    response = client.post("/api/events", json={"name": "webapp_open"})
    assert response.status_code == 401

    headers = {"X-Telegram-Init-Data": signed_init_data(TOKEN, int(time.time()))}
    assert client.post("/api/events", json={"name": "webapp_open"}, headers=headers).status_code == 204
