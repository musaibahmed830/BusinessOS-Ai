"""FastAPI application entrypoint (SRS §8.1, §10.1).

- Versioned /v1 API, OpenAPI contract, consistent envelope.
- Seeds permission/role/industry catalogue at startup (idempotent).
- Structured error handling with a consistent envelope.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.orm import Session

from app.api.v1 import ai as ai_router
from app.api.v1 import auth as auth_router
from app.api.v1 import catalogue as catalogue_router
from app.api.v1 import crm as crm_router
from app.api.v1 import finance as finance_router
from app.api.v1 import hr as hr_router
from app.api.v1 import inventory as inventory_router
from app.api.v1 import purchases as purchases_router
from app.api.v1 import sales as sales_router
from app.api.v1 import tasks as tasks_router
from app.api.v1 import tenancy as tenancy_router
from app.core.config import get_settings
from app.core.database import Base, engine, SessionLocal
from app.services.seed import seed_all

settings = get_settings()
logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("businessos")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create tables + seed in development/test. Production uses Alembic migrations.
    if settings.app_env in {"development", "test"}:
        Base.metadata.create_all(bind=engine)
        db: Session = SessionLocal()
        try:
            seed_all(db)
        finally:
            db.close()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Universal AI Business Manager — backend API (mobile-only product, SRS v1.0).",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url=f"{settings.api_v1_prefix}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_HTTP_ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
}


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    code = _HTTP_ERROR_CODES.get(exc.status_code, f"HTTP_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": code, "message": message}},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    field_errors = [
        {"loc": ".".join(str(x) for x in e["loc"] if x != "body"), "msg": e["msg"]}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Request validation failed",
                "field_errors": field_errors,
            }
        },
    )


@app.get("/health", tags=["ops"])
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


@app.get("/privacy", response_class=HTMLResponse, tags=["legal"])
def privacy_policy() -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>BusinessOS AI Privacy Policy</title></head>"
        "<body style='font-family:sans-serif;max-width:720px;margin:40px auto;padding:0 16px'>"
        "<h1>BusinessOS AI Privacy Policy</h1>"
        "<p>BusinessOS AI processes account identity (name, email/phone), business records you enter, and optional "
        "voice commands solely to operate your workspace.</p>"
        "<ul><li>Audio retention is disabled by default unless you enable Retain Audio.</li>"
        "<li>No third-party ad tracking or cross-app profiling is performed.</li>"
        "<li>You can export or permanently delete your account inside Profile & Settings -&gt; Account &amp; Privacy.</li></ul>"
        "</body></html>"
    )


@app.get("/terms", response_class=HTMLResponse, tags=["legal"])
def terms_of_service() -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>BusinessOS AI Terms of Service</title></head>"
        "<body style='font-family:sans-serif;max-width:720px;margin:40px auto;padding:0 16px'>"
        "<h1>BusinessOS AI Terms of Service</h1>"
        "<p>BusinessOS AI provides business management software. AI drafts, accounting summaries, and payroll totals "
        "require human review before posting or filing. You remain responsible for verifying tax and regulatory compliance "
        "in your jurisdiction.</p></body></html>"
    )


@app.get("/account-deletion", response_class=HTMLResponse, tags=["legal"])
def account_deletion_info() -> str:
    return (
        "<!doctype html><html><head><meta charset='utf-8'><title>BusinessOS AI Account Deletion</title></head>"
        "<body style='font-family:sans-serif;max-width:720px;margin:40px auto;padding:0 16px'>"
        "<h1>Delete Your BusinessOS AI Account</h1>"
        "<p>Open the BusinessOS AI mobile app -&gt; Profile &amp; Settings -&gt; Security &amp; Privacy -&gt; Delete Account, "
        "enter your password, and confirm. All active device tokens and personal identifiers are permanently removed.</p>"
        "</body></html>"
    )


app.include_router(auth_router.router, prefix=settings.api_v1_prefix)
app.include_router(tenancy_router.router, prefix=settings.api_v1_prefix)
app.include_router(catalogue_router.router, prefix=settings.api_v1_prefix)
app.include_router(inventory_router.router, prefix=settings.api_v1_prefix)
app.include_router(sales_router.router, prefix=settings.api_v1_prefix)
app.include_router(finance_router.router, prefix=settings.api_v1_prefix)
app.include_router(ai_router.router, prefix=settings.api_v1_prefix)
app.include_router(purchases_router.router, prefix=settings.api_v1_prefix)
app.include_router(crm_router.router, prefix=settings.api_v1_prefix)
app.include_router(hr_router.router, prefix=settings.api_v1_prefix)
app.include_router(tasks_router.router, prefix=settings.api_v1_prefix)
