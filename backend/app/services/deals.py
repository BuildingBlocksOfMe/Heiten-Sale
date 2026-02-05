from __future__ import annotations

import secrets
from datetime import datetime

from sqlmodel import Session, select

from app.models import CreatedVia, Deal, DealStatus
from app.utils import canonicalize_url, compact_whitespace, utcnow


def _safe_title(s: str | None) -> str:
    return compact_whitespace(s or "")[:300]


def _safe_summary(s: str | None) -> str:
    return compact_whitespace(s or "")[:2000]


def _safe_tags(s: str | None) -> str:
    return compact_whitespace(s or "")[:300]


def upsert_deal(
    session: Session,
    *,
    title: str | None,
    summary: str | None,
    url: str | None,
    image_url: str | None = None,
    prefecture: str | None = None,
    city: str | None = None,
    tags: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    status: DealStatus = DealStatus.active,
    created_via: CreatedVia = CreatedVia.scrape,
    source_id: int | None = None,
    created_by_user_id: int | None = None,
    allow_url_empty: bool = True,
) -> Deal:
    """
    Canonical URL based upsert to keep data clean.

    - If URL is empty and allow_url_empty, create a unique canonical URL.
    - If existing deal exists, merge without wiping human edits.
    """
    raw_url = (url or "").strip()
    if raw_url:
        canonical = canonicalize_url(raw_url)
    else:
        if not allow_url_empty:
            raise ValueError("url_required")
        canonical = canonicalize_url("https://example.invalid/deal") + f"?t={secrets.token_urlsafe(8)}"
        raw_url = ""

    existing = session.exec(select(Deal).where(Deal.canonical_url == canonical)).first()
    now = utcnow()

    if not existing:
        deal = Deal(
            title=_safe_title(title),
            summary=_safe_summary(summary),
            url=raw_url or canonical,
            canonical_url=canonical,
            image_url=(image_url or None),
            prefecture=(prefecture or None),
            city=(city or None),
            tags=_safe_tags(tags),
            start_at=start_at,
            end_at=end_at,
            status=status,
            created_via=created_via,
            source_id=source_id,
            created_by_user_id=created_by_user_id,
            updated_at=now,
            created_at=now,
        )
        session.add(deal)
        session.commit()
        session.refresh(deal)
        return deal

    # Merge strategy: never erase non-empty with empty
    incoming_title = _safe_title(title)
    if incoming_title and (incoming_title != existing.title):
        existing.title = incoming_title

    incoming_summary = _safe_summary(summary)
    if incoming_summary and (incoming_summary != existing.summary):
        existing.summary = incoming_summary

    if raw_url and raw_url != existing.url:
        existing.url = raw_url
        existing.canonical_url = canonical  # stable

    if image_url and (not existing.image_url):
        existing.image_url = image_url

    # Prefer human edits on prefecture/tags if already set
    if existing.created_via == CreatedVia.scrape:
        if prefecture is not None:
            existing.prefecture = prefecture or None
        if city is not None:
            existing.city = city or None
        incoming_tags = _safe_tags(tags)
        if incoming_tags:
            existing.tags = incoming_tags
    else:
        if (not existing.prefecture) and prefecture:
            existing.prefecture = prefecture
        if (not existing.city) and city:
            existing.city = city
        if (not existing.tags) and tags:
            existing.tags = _safe_tags(tags)

    if start_at and (existing.start_at is None):
        existing.start_at = start_at
    if end_at:
        if existing.end_at is None or end_at > existing.end_at:
            existing.end_at = end_at

    # Never auto-unhide/hijack manual moderation
    if existing.status in (DealStatus.hidden, DealStatus.draft):
        pass
    else:
        # Allow explicit expired from admin or by end_at elsewhere
        existing.status = status

    existing.updated_at = now
    session.add(existing)
    session.commit()
    session.refresh(existing)
    return existing

