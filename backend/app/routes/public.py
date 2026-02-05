from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.db import get_session
from app.models import Deal, DealStatus
from app.utils import utcnow


router = APIRouter()

templates = Jinja2Templates(directory="app/templates")

router.mount("/static", StaticFiles(directory="app/static"), name="static")


@dataclass
class DealView:
    id: int
    title: str
    summary: str
    url: str
    prefecture: str | None
    end_at: datetime | None
    updated_at: datetime
    is_expired: bool


def _is_expired(deal: Deal, now: datetime) -> bool:
    if deal.status == DealStatus.expired:
        return True
    if deal.end_at and now > deal.end_at:
        return True
    return False


@router.get("/", response_class=HTMLResponse)
def list_deals(
    request: Request,
    q: str | None = Query(default=None),
    prefecture: str | None = Query(default=None),
    include_expired: int = Query(default=0),
    session: Session = Depends(get_session),
):
    now = utcnow()

    stmt = select(Deal).where(Deal.status != DealStatus.hidden).where(Deal.status != DealStatus.draft)

    if q:
        stmt = stmt.where(
            (Deal.title.contains(q.strip()))
            | (Deal.summary.contains(q.strip()))
            | (Deal.tags.contains(q.strip()))
        )

    if prefecture:
        if prefecture == "未設定":
            stmt = stmt.where(Deal.prefecture.is_(None))
        else:
            stmt = stmt.where(Deal.prefecture == prefecture)

    deals = session.exec(stmt).all()

    views: list[DealView] = []
    for d in deals:
        expired = _is_expired(d, now)
        if (not include_expired) and expired:
            continue
        views.append(
            DealView(
                id=d.id or 0,
                title=d.title,
                summary=d.summary,
                url=d.url,
                prefecture=d.prefecture,
                end_at=d.end_at,
                updated_at=d.updated_at,
                is_expired=expired,
            )
        )

    # Sort: active first, then expired; within each, newest updated first
    views.sort(key=lambda x: (x.is_expired, -x.updated_at.timestamp()))

    # Prefecture options from DB (distinct non-null)
    p_rows = session.exec(select(Deal.prefecture).where(Deal.prefecture.is_not(None)).distinct()).all()
    prefecture_options = sorted({p for p in p_rows if p})

    return templates.TemplateResponse(
        "public_list.html",
        {
            "request": request,
            "deals": views,
            "q": q,
            "prefecture": prefecture,
            "include_expired": bool(include_expired),
            "prefecture_options": prefecture_options,
        },
    )


@router.get("/deals/{deal_id}", response_class=HTMLResponse)
def deal_detail(
    request: Request,
    deal_id: int,
    session: Session = Depends(get_session),
):
    deal = session.get(Deal, deal_id)
    if not deal:
        return HTMLResponse("Not found", status_code=404)

    is_expired = _is_expired(deal, utcnow())
    return templates.TemplateResponse(
        "public_detail.html",
        {"request": request, "deal": deal, "is_expired": is_expired},
    )

