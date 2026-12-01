"""Limit how often one caller may try to log in, reset a password or accept an invite.

Without this, someone can try thousands of passwords against an account. Counts are kept in Redis
for a fixed time window: the first try starts the window, and the counter disappears when it ends.

If Redis cannot be reached the request is ALLOWED (and the failure logged): a Redis fault must not
lock every customer out of the product.
"""

import hashlib
import logging

import redis.asyncio as aioredis
from fastapi import Request

from app.core.config import settings
from app.core.exceptions import RateLimitedException

logger = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    """The caller's own address.

    In production the app sits behind the Caddy proxy, so the connection comes from Caddy and the
    real address is in ``X-Forwarded-For``. Caddy writes that header itself and the api is not
    reachable any other way. The LAST entry is the one added by our proxy, so it is the one used.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


async def limit(action: str, who: str, max_tries: int, window_seconds: int) -> None:
    """Count one try of ``action`` by ``who``; refuse once there are more than ``max_tries``.

    Args:
        action: What is being tried, for example "login".
        who: What is being counted: an address, an email, or both.
        max_tries: How many tries are allowed inside one window.
        window_seconds: How long the window lasts.

    Raises:
        RateLimitedException: Too many tries; says how long is left.
    """
    if not settings.rate_limit_enabled:
        return
    # Hashed so email addresses are not readable in Redis.
    key = f"ratelimit:{action}:{hashlib.sha256(who.encode()).hexdigest()}"
    try:
        client = aioredis.from_url(settings.redis_url)
        try:
            # Create the counter WITH its expiry first, so a counter can never be left behind
            # without one (which would block that person for ever).
            await client.set(key, 0, ex=window_seconds, nx=True)
            tries = await client.incr(key)
            seconds_left = await client.ttl(key)
        finally:
            await client.aclose()
    except Exception:
        logger.error("Rate limit check failed; allowing the request", exc_info=True)
        return

    if tries > max_tries:
        logger.warning("Rate limit reached", extra={"action": action})
        raise RateLimitedException(retry_after_seconds=max(seconds_left, 1))


# ---- The limits, in one place ----

FIFTEEN_MINUTES = 15 * 60
ONE_HOUR = 60 * 60


async def limit_login(request: Request, email: str) -> None:
    """Three counters: this person from this address, this address, and this account from anywhere."""
    ip = client_ip(request)
    await limit("login-pair", f"{ip}|{email}", 10, FIFTEEN_MINUTES)
    await limit("login-address", ip, 100, FIFTEEN_MINUTES)  # generous: a whole office shares one address
    await limit("login-account", email, 50, ONE_HOUR)  # guessing one account from many addresses


async def limit_email_sending(request: Request, email: str) -> None:
    """Endpoints that send an email, so nobody's inbox can be flooded through us."""
    await limit("email-account", email, 5, ONE_HOUR)
    await limit("email-address", client_ip(request), 30, ONE_HOUR)


async def limit_by_address(request: Request, action: str, max_tries: int = 60) -> None:
    """Forms that take a token or a password: a count per address, per action."""
    await limit(action, client_ip(request), max_tries, FIFTEEN_MINUTES)
