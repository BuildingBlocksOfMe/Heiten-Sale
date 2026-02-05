from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel, Index, Column, String


class SourceType(str, Enum):
    rakuten = "rakuten"
    yahoo = "yahoo"
    store_site = "store_site"
    sns = "sns"
    manual = "manual"


class DealStatus(str, Enum):
    active = "active"
    expired = "expired"
    hidden = "hidden"
    draft = "draft"


class CreatedVia(str, Enum):
    scrape = "scrape"
    admin = "admin"
    user = "user"


class Source(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    type: SourceType = Field(index=True)
    name: str = Field(default="", max_length=200)

    url: str = Field(sa_column=Column(String, nullable=False))
    keyword: str = Field(default="", max_length=200)
    prefecture: str | None = Field(default=None, max_length=20, index=True)

    is_enabled: bool = Field(default=True, index=True)
    last_run_at: datetime | None = Field(default=None, index=True)
    fail_count: int = Field(default=0)

    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(sa_column=Column(String, unique=True, index=True, nullable=False))

    is_frozen: bool = Field(default=False, index=True)
    is_shadowbanned: bool = Field(default=False, index=True)

    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    last_posted_at: datetime | None = Field(default=None, index=True)


class Deal(SQLModel, table=True):
    __table_args__ = (
        Index("ix_deal_canonical_url_unique", "canonical_url", unique=True),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    title: str = Field(default="", max_length=300, index=True)
    summary: str = Field(default="", max_length=2000)

    url: str = Field(sa_column=Column(String, nullable=False))
    canonical_url: str = Field(sa_column=Column(String, nullable=False))
    image_url: str | None = Field(default=None, max_length=1000)

    prefecture: str | None = Field(default=None, max_length=20, index=True)
    city: str | None = Field(default=None, max_length=50, index=True)

    tags: str = Field(default="", max_length=300, index=True)  # comma-separated for MVP

    start_at: datetime | None = Field(default=None, index=True)
    end_at: datetime | None = Field(default=None, index=True)

    status: DealStatus = Field(default=DealStatus.active, index=True)
    created_via: CreatedVia = Field(default=CreatedVia.scrape, index=True)

    source_id: int | None = Field(default=None, index=True)
    created_by_user_id: int | None = Field(default=None, index=True)

    flags_count: int = Field(default=0, index=True)

    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class MagicLinkPurpose(str, Enum):
    post = "post"
    edit = "edit"


class MagicLinkToken(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, max_length=320)
    purpose: MagicLinkPurpose = Field(index=True)

    token_hash: str = Field(sa_column=Column(String, unique=True, nullable=False))
    deal_id: int | None = Field(default=None, index=True)
    draft_title: str | None = Field(default=None, max_length=300)
    draft_summary: str | None = Field(default=None, max_length=2000)
    draft_url: str | None = Field(default=None, max_length=2000)
    draft_prefecture: str | None = Field(default=None, max_length=20)
    draft_end_date: str | None = Field(default=None, max_length=20)  # YYYY-MM-DD
    draft_tags: str | None = Field(default=None, max_length=300)
    expires_at: datetime = Field(index=True)
    used_at: datetime | None = Field(default=None, index=True)

    created_ip: str | None = Field(default=None, max_length=100)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class Report(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    deal_id: int = Field(index=True)
    reason: str = Field(default="", max_length=200)
    details: str = Field(default="", max_length=2000)
    created_ip: str | None = Field(default=None, max_length=100)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class ThrottleEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = Field(index=True, max_length=50)  # e.g. post_ip, post_email, report_ip
    key: str = Field(index=True, max_length=200)  # ip or email
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)

