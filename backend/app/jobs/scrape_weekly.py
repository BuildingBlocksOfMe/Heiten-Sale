from __future__ import annotations

import sys
import traceback

from sqlmodel import Session, select

from app.db import engine, init_db
from app.models import CreatedVia, DealStatus, Source, SourceType
from app.scrapers.rakuten import scrape_rakuten_search
from app.scrapers.store_site import scrape_store_site
from app.scrapers.yahoo import scrape_yahoo_search
from app.scrapers.sns import scrape_sns
from app.services.deals import upsert_deal
from app.utils import utcnow


def run() -> int:
    init_db()
    now = utcnow()

    ok_sources = 0
    fail_sources = 0
    ok_deals = 0

    with Session(engine) as session:
        sources = session.exec(select(Source).where(Source.is_enabled == True)).all()  # noqa: E712
        print(f"[scrape] sources={len(sources)} at {now.isoformat()}")

        for src in sources:
            print(f"[scrape] source id={src.id} type={src.type} url={src.url}")
            try:
                candidates = []
                if src.type == SourceType.rakuten:
                    candidates = scrape_rakuten_search(src.url, keyword=src.keyword or "", prefecture=src.prefecture)
                elif src.type == SourceType.yahoo:
                    candidates = scrape_yahoo_search(src.url, keyword=src.keyword or "", prefecture=src.prefecture)
                elif src.type == SourceType.store_site:
                    candidates = scrape_store_site(src.url, keyword=src.keyword or "", prefecture=src.prefecture)
                elif src.type == SourceType.sns:
                    candidates = scrape_sns(src.url, keyword=src.keyword or "", prefecture=src.prefecture)
                else:
                    candidates = []

                src.last_run_at = utcnow()
                src.fail_count = 0
                src.updated_at = utcnow()
                session.add(src)
                session.commit()

                ok_sources += 1
                print(f"[scrape] candidates={len(candidates)}")

                for c in candidates:
                    d = upsert_deal(
                        session,
                        title=c.title,
                        summary=c.summary,
                        url=c.url,
                        image_url=c.image_url,
                        prefecture=c.prefecture,
                        tags=c.tags,
                        end_at=c.end_at,
                        status=DealStatus.active,
                        created_via=CreatedVia.scrape,
                        source_id=src.id,
                        allow_url_empty=False,
                    )
                    ok_deals += 1
                    print(f"[scrape] upsert deal id={d.id}")

            except Exception as e:
                fail_sources += 1
                src.last_run_at = utcnow()
                src.fail_count = (src.fail_count or 0) + 1
                src.updated_at = utcnow()
                session.add(src)
                session.commit()
                print(f"[scrape] ERROR source id={src.id}: {e}", file=sys.stderr)
                traceback.print_exc()

    print(f"[scrape] done ok_sources={ok_sources} fail_sources={fail_sources} ok_deals={ok_deals}")
    return 0 if fail_sources == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run())

