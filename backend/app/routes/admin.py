from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.db import get_session
from app.models import Deal, DealStatus, Source, SourceType, Report, User, CreatedVia
from app.services.deals import upsert_deal
from app.settings import settings
from app.utils import compact_whitespace, utcnow


router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory="app/templates")


def _require_admin(request: Request) -> None:
    if not request.session.get("is_admin"):
        raise PermissionError("admin_required")


@router.get("/login", response_class=HTMLResponse)
def admin_login_form(request: Request):
    return templates.TemplateResponse("admin_login.html", {"request": request, "flash": None})


@router.post("/login")
def admin_login(request: Request, password: str = Form(...)):
    if password != settings.admin_password:
        return templates.TemplateResponse(
            "admin_login.html",
            {"request": request, "flash": "パスワードが違います。"},
            status_code=403,
        )
    request.session["is_admin"] = True
    return RedirectResponse(url="/admin/", status_code=303)


@router.get("/logout")
def admin_logout(request: Request):
    request.session.pop("is_admin", None)
    return RedirectResponse(url="/", status_code=303)


@router.get("/", response_class=HTMLResponse)
def admin_dashboard(request: Request, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)

    deals = session.exec(select(Deal)).all()
    sources = session.exec(select(Source)).all()
    reports = session.exec(select(Report)).all()
    users = session.exec(select(User)).all()
    counts = {
        "deals": len(deals),
        "flagged": len([d for d in deals if (d.flags_count or 0) > 0]),
        "sources": len(sources),
        "sources_enabled": len([s for s in sources if s.is_enabled]),
        "reports": len(reports),
        "users": len(users),
        "users_frozen": len([u for u in users if u.is_frozen]),
    }
    return templates.TemplateResponse("admin_dashboard.html", {"request": request, "counts": counts})


@router.get("/deals", response_class=HTMLResponse)
def admin_deals(
    request: Request,
    q: str | None = None,
    prefecture: str | None = None,
    status: str | None = None,
    session: Session = Depends(get_session),
):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)

    stmt = select(Deal)
    if q:
        qs = q.strip()
        stmt = stmt.where((Deal.title.contains(qs)) | (Deal.summary.contains(qs)) | (Deal.tags.contains(qs)))
    if prefecture:
        stmt = stmt.where(Deal.prefecture == prefecture)
    if status:
        stmt = stmt.where(Deal.status == status)

    deals = session.exec(stmt).all()
    deals.sort(key=lambda d: -(d.updated_at.timestamp() if d.updated_at else 0))
    statuses = [s.value for s in DealStatus]
    return templates.TemplateResponse(
        "admin_deals.html",
        {
            "request": request,
            "deals": deals,
            "q": q,
            "prefecture": prefecture,
            "status": status,
            "statuses": statuses,
        },
    )


@router.get("/deals/new", response_class=HTMLResponse)
def admin_deal_new(request: Request):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    statuses = [s.value for s in DealStatus]
    return templates.TemplateResponse(
        "admin_deal_form.html",
        {"request": request, "deal": None, "action": "/admin/deals/new", "statuses": statuses, "end_date_value": ""},
    )


@router.post("/deals/new")
def admin_deal_create(
    request: Request,
    title: str = Form(...),
    summary: str = Form(""),
    url: str = Form(""),
    prefecture: str = Form(""),
    end_date: str = Form(""),
    tags: str = Form(""),
    status: str = Form("active"),
    session: Session = Depends(get_session),
):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)

    end_at = None
    if end_date.strip():
        try:
            end_at = datetime.strptime(end_date.strip(), "%Y-%m-%d")
        except ValueError:
            end_at = None

    deal = upsert_deal(
        session,
        title=title,
        summary=summary,
        url=url,
        prefecture=prefecture.strip()[:20] or None,
        tags=tags,
        end_at=end_at,
        status=DealStatus(status),
        created_via=CreatedVia.admin,
        allow_url_empty=True,
    )
    return RedirectResponse(url=f"/admin/deals/{deal.id}/edit", status_code=303)


@router.get("/deals/{deal_id}/edit", response_class=HTMLResponse)
def admin_deal_edit(request: Request, deal_id: int, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    deal = session.get(Deal, deal_id)
    if not deal:
        return HTMLResponse("Not found", status_code=404)
    statuses = [s.value for s in DealStatus]
    end_date_value = deal.end_at.strftime("%Y-%m-%d") if deal.end_at else ""
    return templates.TemplateResponse(
        "admin_deal_form.html",
        {
            "request": request,
            "deal": deal,
            "action": f"/admin/deals/{deal_id}/edit",
            "statuses": statuses,
            "end_date_value": end_date_value,
        },
    )


@router.post("/deals/{deal_id}/edit")
def admin_deal_update(
    request: Request,
    deal_id: int,
    title: str = Form(...),
    summary: str = Form(""),
    url: str = Form(""),
    prefecture: str = Form(""),
    end_date: str = Form(""),
    tags: str = Form(""),
    status: str = Form("active"),
    session: Session = Depends(get_session),
):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    deal = session.get(Deal, deal_id)
    if not deal:
        return HTMLResponse("Not found", status_code=404)

    deal.title = compact_whitespace(title)[:300]
    deal.summary = compact_whitespace(summary)[:2000]
    if url.strip():
        deal.url = url.strip()[:2000]
        # canonical_url is intentionally NOT updated here to avoid surprise merges
    deal.prefecture = prefecture.strip()[:20] or None
    deal.tags = compact_whitespace(tags)[:300]

    deal.end_at = None
    if end_date.strip():
        try:
            deal.end_at = datetime.strptime(end_date.strip(), "%Y-%m-%d")
        except ValueError:
            pass

    deal.status = DealStatus(status)
    deal.updated_at = utcnow()
    session.add(deal)
    session.commit()
    return RedirectResponse(url=f"/admin/deals/{deal_id}/edit", status_code=303)


@router.post("/deals/{deal_id}/hide")
def admin_deal_hide(request: Request, deal_id: int, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    deal = session.get(Deal, deal_id)
    if deal:
        deal.status = DealStatus.hidden
        deal.updated_at = utcnow()
        session.add(deal)
        session.commit()
    return RedirectResponse(url="/admin/deals", status_code=303)


@router.get("/sources", response_class=HTMLResponse)
def admin_sources(request: Request, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    sources = session.exec(select(Source)).all()
    sources.sort(key=lambda s: -(s.updated_at.timestamp() if s.updated_at else 0))
    return templates.TemplateResponse("admin_sources.html", {"request": request, "sources": sources})


@router.get("/sources/new", response_class=HTMLResponse)
def admin_source_new(request: Request):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    types = [t.value for t in SourceType]
    return templates.TemplateResponse(
        "admin_source_form.html",
        {"request": request, "source": None, "action": "/admin/sources/new", "types": types},
    )


@router.post("/sources/new")
def admin_source_create(
    request: Request,
    type: str = Form(...),
    name: str = Form(""),
    url: str = Form(...),
    keyword: str = Form(""),
    prefecture: str = Form(""),
    session: Session = Depends(get_session),
):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    src = Source(
        type=SourceType(type),
        name=compact_whitespace(name)[:200],
        url=url.strip(),
        keyword=compact_whitespace(keyword)[:200],
        prefecture=prefecture.strip()[:20] or None,
        is_enabled=True,
        updated_at=utcnow(),
        created_at=utcnow(),
    )
    session.add(src)
    session.commit()
    return RedirectResponse(url="/admin/sources", status_code=303)


@router.get("/sources/{source_id}/edit", response_class=HTMLResponse)
def admin_source_edit(request: Request, source_id: int, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    src = session.get(Source, source_id)
    if not src:
        return HTMLResponse("Not found", status_code=404)
    types = [t.value for t in SourceType]
    return templates.TemplateResponse(
        "admin_source_form.html",
        {"request": request, "source": src, "action": f"/admin/sources/{source_id}/edit", "types": types},
    )


@router.post("/sources/{source_id}/edit")
def admin_source_update(
    request: Request,
    source_id: int,
    type: str = Form(...),
    name: str = Form(""),
    url: str = Form(...),
    keyword: str = Form(""),
    prefecture: str = Form(""),
    session: Session = Depends(get_session),
):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    src = session.get(Source, source_id)
    if not src:
        return HTMLResponse("Not found", status_code=404)
    src.type = SourceType(type)
    src.name = compact_whitespace(name)[:200]
    src.url = url.strip()
    src.keyword = compact_whitespace(keyword)[:200]
    src.prefecture = prefecture.strip()[:20] or None
    src.updated_at = utcnow()
    session.add(src)
    session.commit()
    return RedirectResponse(url="/admin/sources", status_code=303)


@router.post("/sources/{source_id}/toggle")
def admin_source_toggle(request: Request, source_id: int, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    src = session.get(Source, source_id)
    if src:
        src.is_enabled = not src.is_enabled
        src.updated_at = utcnow()
        session.add(src)
        session.commit()
    return RedirectResponse(url="/admin/sources", status_code=303)


@router.get("/reports", response_class=HTMLResponse)
def admin_reports(request: Request, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    reports = session.exec(select(Report)).all()
    reports.sort(key=lambda r: -(r.created_at.timestamp() if r.created_at else 0))
    return templates.TemplateResponse("admin_reports.html", {"request": request, "reports": reports})


@router.get("/users", response_class=HTMLResponse)
def admin_users(request: Request, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    users = session.exec(select(User)).all()
    users.sort(key=lambda u: (u.is_frozen, -(u.created_at.timestamp() if u.created_at else 0)))
    return templates.TemplateResponse("admin_users.html", {"request": request, "users": users})


@router.post("/users/{user_id}/toggle-freeze")
def admin_user_toggle_freeze(request: Request, user_id: int, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    u = session.get(User, user_id)
    if u:
        u.is_frozen = not u.is_frozen
        session.add(u)
        session.commit()
    return RedirectResponse(url="/admin/users", status_code=303)


@router.post("/users/{user_id}/toggle-shadowban")
def admin_user_toggle_shadowban(request: Request, user_id: int, session: Session = Depends(get_session)):
    try:
        _require_admin(request)
    except PermissionError:
        return RedirectResponse(url="/admin/login", status_code=303)
    u = session.get(User, user_id)
    if u:
        u.is_shadowbanned = not u.is_shadowbanned
        session.add(u)
        session.commit()
    return RedirectResponse(url="/admin/users", status_code=303)

