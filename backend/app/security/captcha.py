from __future__ import annotations

import httpx

from app.settings import settings


async def verify_turnstile(token: str | None, remoteip: str | None) -> bool:
    """
    If TURNSTILE_SECRET is not configured, skip verification (dev mode).
    """
    if not settings.turnstile_secret:
        return True
    if not token:
        return False

    data = {"secret": settings.turnstile_secret, "response": token}
    if remoteip:
        data["remoteip"] = remoteip

    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.post("https://challenges.cloudflare.com/turnstile/v0/siteverify", data=data)
        r.raise_for_status()
        payload = r.json()
        return bool(payload.get("success"))

