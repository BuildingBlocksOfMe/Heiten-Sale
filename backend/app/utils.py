from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Iterable
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode


TRACKING_PARAM_PREFIXES: tuple[str, ...] = ("utm_",)
TRACKING_PARAMS: set[str] = {
    "gclid",
    "fbclid",
    "yclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_",
    "sc_i",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def canonicalize_url(url: str) -> str:
    url = url.strip()
    p = urlparse(url)
    scheme = p.scheme.lower() or "https"
    netloc = p.netloc.lower()
    path = p.path or "/"
    # strip trailing slash except root
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    # remove tracking params; keep stable ordering
    query_items = []
    for k, v in parse_qsl(p.query, keep_blank_values=True):
        lk = k.lower()
        if any(lk.startswith(pref) for pref in TRACKING_PARAM_PREFIXES):
            continue
        if lk in TRACKING_PARAMS:
            continue
        query_items.append((k, v))
    query = urlencode(query_items, doseq=True)

    fragment = ""  # drop fragments
    return urlunparse((scheme, netloc, path, "", query, fragment))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def split_tags(tags_csv: str) -> list[str]:
    raw = [t.strip() for t in (tags_csv or "").split(",")]
    return [t for t in raw if t]


def compact_whitespace(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def contains_any_keyword(text: str, keywords: Iterable[str]) -> bool:
    t = (text or "").lower()
    return any(k.lower() in t for k in keywords if k)

