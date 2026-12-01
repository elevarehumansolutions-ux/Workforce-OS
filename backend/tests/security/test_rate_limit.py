"""Limits on repeated login, email and token attempts (app/core/rate_limit.py).

The counters live in Redis and outlast a test, so every test uses an address and email of its own.
"""
import uuid

import pytest

from app.core import rate_limit
from app.core.config import settings

LOGIN = "/api/v1/auth/login"
FORGOT = "/api/v1/auth/forgot-password"
PREVIEW = "/api/v1/auth/invite-preview"


@pytest.fixture
def limits_on(monkeypatch, no_rate_limits):
    monkeypatch.setattr(settings, "rate_limit_enabled", True)


def _from_a_new_address() -> dict:
    """The header the proxy would set, with a value no other test uses."""
    return {"X-Forwarded-For": f"test-{uuid.uuid4()}"}


def _email() -> str:
    return f"rl-{uuid.uuid4().hex[:12]}@example.com"


async def _try_login(client, email, headers):
    return await client.post(LOGIN, json={"email": email, "password": "Wrong-password1"}, headers=headers)


@pytest.mark.asyncio
async def test_the_eleventh_login_try_is_refused_with_the_wait_time(client, limits_on):
    email, headers = _email(), _from_a_new_address()

    first_ten = [(await _try_login(client, email, headers)).status_code for _ in range(10)]
    eleventh = await _try_login(client, email, headers)

    assert 429 not in first_ten
    assert eleventh.status_code == 429
    assert eleventh.json()["code"] == "RATE_LIMITED"
    assert "Wait" in eleventh.json()["message"]
    assert int(eleventh.headers["retry-after"]) > 0


@pytest.mark.asyncio
async def test_one_persons_limit_does_not_lock_out_others(client, limits_on):
    headers = _from_a_new_address()
    blocked = _email()
    for _ in range(11):
        await _try_login(client, blocked, headers)

    colleague = await _try_login(client, _email(), headers)  # same office address, other account
    same_account_elsewhere = await _try_login(client, blocked, _from_a_new_address())

    assert colleague.status_code != 429
    assert same_account_elsewhere.status_code != 429


@pytest.mark.asyncio
async def test_guessing_one_account_from_many_addresses_is_stopped(client, limits_on):
    email = _email()
    for _ in range(50):
        await _try_login(client, email, _from_a_new_address())

    next_try = await _try_login(client, email, _from_a_new_address())

    assert next_try.status_code == 429


@pytest.mark.asyncio
async def test_password_reset_emails_are_limited_for_unknown_addresses_too(client, limits_on):
    email = _email()  # nobody has this account
    codes = [
        (await client.post(FORGOT, json={"email": email}, headers=_from_a_new_address())).status_code
        for _ in range(6)
    ]

    assert codes[:5] == [200] * 5
    assert codes[5] == 429


@pytest.mark.asyncio
async def test_token_forms_are_limited_by_address(client, limits_on):
    headers = _from_a_new_address()
    for _ in range(60):
        await client.post(PREVIEW, json={"token": "not-a-real-token"}, headers=headers)

    refused = await client.post(PREVIEW, json={"token": "not-a-real-token"}, headers=headers)
    elsewhere = await client.post(PREVIEW, json={"token": "not-a-real-token"}, headers=_from_a_new_address())

    assert refused.status_code == 429
    assert elsewhere.status_code != 429


@pytest.mark.asyncio
async def test_when_redis_is_down_the_request_is_allowed(monkeypatch, limits_on):
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:1/0")  # nothing listens there

    for _ in range(3):
        await rate_limit.limit("down", "someone", 1, 60)  # no exception, even over the limit


def test_the_address_added_by_the_proxy_is_the_one_used():
    class Fake:
        headers = {"x-forwarded-for": "6.6.6.6, 41.58.1.2"}  # first entry typed by the caller
        client = None

    assert rate_limit.client_ip(Fake()) == "41.58.1.2"
