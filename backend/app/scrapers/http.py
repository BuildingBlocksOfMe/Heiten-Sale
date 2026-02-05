from __future__ import annotations

import time

import httpx


DEFAULT_HEADERS = {
    "User-Agent": "SaleScoopBot/0.1 (+https://example.invalid; contact: admin@example.invalid)",
    "Accept-Language": "ja,en;q=0.8",
}


def fetch_html(url: str, *, timeout_seconds: int = 20, sleep_seconds: float = 1.0) -> str:
    # simple politeness delay
    if sleep_seconds:
        time.sleep(sleep_seconds)

    with httpx.Client(timeout=timeout_seconds, headers=DEFAULT_HEADERS, follow_redirects=True) as client:
        r = client.get(url)
        r.raise_for_status()
        return r.text

