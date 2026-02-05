from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.db import get_session
from app.models import (
    Deal,
    DealStatus,
    CreatedVia,
    MagicLinkPurpose,
    MagicLinkToken,
    Report,
    User,
)
from app.security.captcha import verify_turnstile
from app.security.throttle import ThrottleError, record_and_check
from app.services.deals import upsert_deal
from app.services.email import send_magic_link
from app.settings import settings
from app.utils import canonicalize_url, compact_whitespace, hash_token, normalize_email, utcnow


router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

BANNED_KEYWORDS = (
    "casino",
    "free money",
    "仮想通貨",
    "投資",
    "副業",
    "出会い",
    "アダルト",
)


def _client_ip(request: Request) -> str:
    # MVP: trust direct connection; for proxies use forwarded headers later
    return request.client.host if request.client else "unknown"


@router.get("/submit", response_class=HTMLResponse)
def submit_form(request: Request):
    return templates.TemplateResponse(
        "submit.html",
        {
            "request": request,
            "flash": None,
            "flash_kind": None,
            "turnstile_sitekey": settings.turnstile_sitekey,
        },
    )


@router.post("/submit", response_class=HTMLResponse)
async def submit_request_link(
    request: Request,
    email: str = Form(...),
    title: str = Form(...),
    summary: str = Form(""),
    url: str = Form(""),
    prefecture: str = Form(""),
    end_date: str = Form(""),
    tags: str = Form(""),
    cf_turnstile_response: str | None = Form(default=None, alias="cf-turnstile-response"),
    session: Session = Depends(get_session),
):
    ip = _client_ip(request)
    norm_email = normalize_email(email)

    # Anti-spam: throttle
    try:
        record_and_check(session, kind="post_ip", key=ip, limit=5, window_seconds=60 * 10)
        record_and_check(session, kind="post_email", key=norm_email, limit=3, window_seconds=60 * 30)
    except ThrottleError:
        return templates.TemplateResponse(
            "submit.html",
            {
                "request": request,
                "flash": "短時間に投稿が多すぎます。時間を置いて再度お試しください。",
                "flash_kind": "error",
                "turnstile_sitekey": settings.turnstile_sitekey,
            },
            status_code=429,
        )

    # CAPTCHA
    ok = await verify_turnstile(cf_turnstile_response, ip)
    if not ok:
        return templates.TemplateResponse(
            "submit.html",
            {
                "request": request,
                "flash": "CAPTCHAの検証に失敗しました。もう一度お試しください。",
                "flash_kind": "error",
                "turnstile_sitekey": settings.turnstile_sitekey,
            },
            status_code=400,
        )

    # Very small content validation (anti-spam MVP)
    summary_compact = compact_whitespace(summary)
    text_for_check = f"{title} {summary_compact} {url}"
    if any(k.lower() in text_for_check.lower() for k in BANNED_KEYWORDS):
        return templates.TemplateResponse(
            "submit.html",
            {
                "request": request,
                "flash": "投稿内容に不適切な語句が含まれるため投稿できませんでした。",
                "flash_kind": "error",
                "turnstile_sitekey": settings.turnstile_sitekey,
            },
            status_code=400,
        )
    url_count = summary_compact.lower().count("http") + url.lower().count("http")
    if url_count > 3:
        return templates.TemplateResponse(
            "submit.html",
            {
                "request": request,
                "flash": "リンクが多すぎるため投稿できませんでした。",
                "flash_kind": "error",
                "turnstile_sitekey": settings.turnstile_sitekey,
            },
            status_code=400,
        )

    # Create one-time token (store draft payload in session for MVP)
    token = secrets.token_urlsafe(32)
    token_h = hash_token(token)
    expires_at = utcnow() + timedelta(minutes=30)
    mlt = MagicLinkToken(
        email=norm_email,
        purpose=MagicLinkPurpose.post,
        token_hash=token_h,
        expires_at=expires_at,
        created_ip=ip,
        draft_title=compact_whitespace(title)[:300],
        draft_summary=summary_compact[:2000],
        draft_url=url.strip()[:2000] or None,
        draft_prefecture=prefecture.strip()[:20] or None,
        draft_end_date=end_date.strip() or None,
        draft_tags=compact_whitespace(tags)[:300] or None,
    )
    session.add(mlt)
    session.commit()

    confirm_url = f"{settings.app_base_url.rstrip('/')}/confirm?token={token}"
    send_magic_link(
        norm_email,
        subject="【セール速報】投稿の確認リンク",
        body=f"投稿を確定するには、以下のリンクを30分以内に開いてください。\n\n{confirm_url}\n",
    )

    return templates.TemplateResponse(
        "submit.html",
        {
            "request": request,
            "flash": "確認リンクをメールで送りました。メール内のリンクをクリックして投稿を確定してください。",
            "flash_kind": None,
            "turnstile_sitekey": settings.turnstile_sitekey,
        },
    )


@router.get("/confirm", response_class=HTMLResponse)
def confirm_post(request: Request, token: str, session: Session = Depends(get_session)):
    token_h = hash_token(token)
    mlt = session.exec(select(MagicLinkToken).where(MagicLinkToken.token_hash == token_h)).first()
    if not mlt or mlt.used_at is not None or mlt.expires_at < utcnow() or mlt.purpose != MagicLinkPurpose.post:
        return HTMLResponse("リンクが無効です（期限切れ/使用済み）。", status_code=400)

    # Upsert user
    user = session.exec(select(User).where(User.email == mlt.email)).first()
    if not user:
        user = User(email=mlt.email)
        session.add(user)
        session.commit()
        session.refresh(user)

    if user.is_frozen:
        return HTMLResponse("このメールアドレスは凍結されています。", status_code=403)

    end_date = mlt.draft_end_date
    end_at = None
    if end_date:
        try:
            end_at = datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError:
            pass

    # Shadowban: accept but hide from public
    status = DealStatus.hidden if user.is_shadowbanned else DealStatus.active

    deal = upsert_deal(
        session,
        title=mlt.draft_title,
        summary=mlt.draft_summary,
        url=mlt.draft_url,
        prefecture=mlt.draft_prefecture,
        tags=mlt.draft_tags,
        end_at=end_at,
        status=status,
        created_via=CreatedVia.user,
        created_by_user_id=user.id,
        allow_url_empty=True,
    )

    user.last_posted_at = utcnow()
    session.add(user)
    session.commit()

    mlt.used_at = utcnow()
    session.add(mlt)
    session.commit()

    # Create edit token tied to deal_id
    edit_token = secrets.token_urlsafe(32)
    edit_h = hash_token(edit_token)
    edit_mlt = MagicLinkToken(
        email=user.email,
        purpose=MagicLinkPurpose.edit,
        token_hash=edit_h,
        deal_id=deal.id,
        expires_at=utcnow() + timedelta(days=30),
        created_ip=_client_ip(request),
    )
    session.add(edit_mlt)
    session.commit()

    edit_url = f"{settings.app_base_url.rstrip('/')}/edit?token={edit_token}"
    send_magic_link(
        user.email,
        subject="【セール速報】投稿の編集リンク",
        body=f"編集用リンク（30日間有効）です。\n\n{edit_url}\n",
    )

    return templates.TemplateResponse(
        "submit_confirmed.html",
        {"request": request, "deal": deal, "edit_url": edit_url},
    )


@router.get("/edit", response_class=HTMLResponse)
def edit_form(request: Request, token: str, session: Session = Depends(get_session)):
    token_h = hash_token(token)
    mlt = session.exec(select(MagicLinkToken).where(MagicLinkToken.token_hash == token_h)).first()
    if not mlt or mlt.purpose != MagicLinkPurpose.edit or mlt.expires_at < utcnow() or not mlt.deal_id:
        return HTMLResponse("リンクが無効です。", status_code=400)
    deal = session.get(Deal, mlt.deal_id)
    if not deal:
        return HTMLResponse("投稿が見つかりません。", status_code=404)
    end_date_value = deal.end_at.strftime("%Y-%m-%d") if deal.end_at else ""
    return templates.TemplateResponse(
        "edit_deal.html",
        {"request": request, "deal": deal, "token": token, "end_date_value": end_date_value},
    )


@router.post("/edit")
def edit_save(
    request: Request,
    token: str = Form(...),
    title: str = Form(...),
    summary: str = Form(""),
    url: str = Form(""),
    prefecture: str = Form(""),
    end_date: str = Form(""),
    tags: str = Form(""),
    session: Session = Depends(get_session),
):
    token_h = hash_token(token)
    mlt = session.exec(select(MagicLinkToken).where(MagicLinkToken.token_hash == token_h)).first()
    if not mlt or mlt.purpose != MagicLinkPurpose.edit or mlt.expires_at < utcnow() or not mlt.deal_id:
        return HTMLResponse("リンクが無効です。", status_code=400)
    deal = session.get(Deal, mlt.deal_id)
    if not deal:
        return HTMLResponse("投稿が見つかりません。", status_code=404)

    # Update deal (keep canonical_url stable unless URL is given and differs)
    deal.title = compact_whitespace(title)[:300]
    deal.summary = compact_whitespace(summary)[:2000]
    deal.tags = compact_whitespace(tags)[:300]
    deal.prefecture = prefecture.strip()[:20] or None

    if url.strip():
        new_url = url.strip()[:2000]
        deal.url = new_url
        deal.canonical_url = canonicalize_url(new_url)

    deal.end_at = None
    if end_date.strip():
        try:
            deal.end_at = datetime.strptime(end_date.strip(), "%Y-%m-%d")
        except ValueError:
            pass

    deal.updated_at = utcnow()
    session.add(deal)
    session.commit()

    return RedirectResponse(url=f"/deals/{deal.id}", status_code=303)


@router.post("/reports")
def create_report(
    request: Request,
    deal_id: int = Form(...),
    reason: str = Form(""),
    details: str = Form(""),
    session: Session = Depends(get_session),
):
    ip = _client_ip(request)
    try:
        record_and_check(session, kind="report_ip", key=ip, limit=10, window_seconds=60 * 30)
    except ThrottleError:
        return HTMLResponse("通報が多すぎます。時間を置いてください。", status_code=429)

    deal = session.get(Deal, deal_id)
    if not deal:
        return HTMLResponse("Not found", status_code=404)

    rep = Report(
        deal_id=deal_id,
        reason=compact_whitespace(reason)[:200],
        details=compact_whitespace(details)[:2000],
        created_ip=ip,
        created_at=utcnow(),
    )
    session.add(rep)
    deal.flags_count += 1
    deal.updated_at = utcnow()
    session.add(deal)
    session.commit()

    return RedirectResponse(url=f"/deals/{deal_id}", status_code=303)

