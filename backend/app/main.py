from __future__ import annotations

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.db import init_db
from app.settings import settings
from app.routes.public import router as public_router
from app.routes.user import router as user_router
from app.routes.admin import router as admin_router


app = FastAPI(title="Sale Scoop")

app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)


@app.on_event("startup")
def _startup() -> None:
    init_db()


app.include_router(public_router)
app.include_router(user_router)
app.include_router(admin_router)

