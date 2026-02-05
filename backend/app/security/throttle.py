from __future__ import annotations

from datetime import timedelta

from sqlmodel import Session, select

from app.models import ThrottleEvent
from app.utils import utcnow


class ThrottleError(Exception):
    pass


def record_and_check(
    session: Session,
    *,
    kind: str,
    key: str,
    limit: int,
    window_seconds: int,
) -> None:
    """
    DB-backed fixed window throttle (works on multi-instance).
    """
    now = utcnow()
    window_start = now - timedelta(seconds=window_seconds)

    # Count events in window
    cnt = session.exec(
        select(ThrottleEvent)
        .where(ThrottleEvent.kind == kind)
        .where(ThrottleEvent.key == key)
        .where(ThrottleEvent.created_at >= window_start)
    ).all()
    if len(cnt) >= limit:
        raise ThrottleError("rate_limited")

    session.add(ThrottleEvent(kind=kind, key=key, created_at=now))
    session.commit()

