"""ACLI FastAPI application.

Runtime entry point for the API process. Registers middleware, routers, and
health endpoints. Mounted by uvicorn in development and by the API Docker
image in production.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from acli.core.config import get_settings
from acli.core.logging import configure_logging, get_logger
from acli.db.session import init_db
from apps.api.middleware.error_handler import ErrorHandlerMiddleware
from apps.api.middleware.tenant import TenantContextMiddleware
from apps.api.routers.approvals import router as approvals_router
from apps.api.routers.auth import router as auth_router
from apps.api.routers.communications import router as communications_router
from apps.api.routers.dashboard import router as dashboard_router
from apps.api.routers.ingestion_keys import router as ingestion_keys_router
from apps.api.routers.memberships import router as memberships_router
from apps.api.routers.organizations import router as organizations_router
from apps.api.routers.work_items import router as work_items_router

configure_logging(log_level=get_settings().log_level)
logger = get_logger("acli.api")

app = FastAPI(
    title="ACLI - Agentic Communication & Lead Intelligence Platform",
    description="Multi-tenant B2B SaaS that transforms business communications into "
    "evidence-backed, auditable work items.",
    version=get_settings().api_version,
)


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(
    request: Request, _exc: RequestValidationError
) -> JSONResponse:
    """Return validation errors without echoing submitted values."""
    correlation_id = getattr(request.state, "correlation_id", None)
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "correlation_id": correlation_id,
                "detail": {},
            }
        },
        headers={"X-Correlation-ID": correlation_id} if correlation_id else None,
    )


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Normalize framework HTTP errors without reflecting arbitrary detail text."""
    known_errors = {
        401: ("authentication_error", "Authentication is required."),
        403: ("authorization_error", "Access is denied."),
        404: ("not_found", "The requested resource was not found."),
        405: ("method_not_allowed", "The request method is not allowed."),
    }
    code, message = known_errors.get(
        exc.status_code, ("request_error", "The request could not be completed.")
    )
    correlation_id = getattr(request.state, "correlation_id", None)
    headers = {"X-Correlation-ID": correlation_id} if correlation_id else {}
    if exc.headers and "WWW-Authenticate" in exc.headers:
        headers["WWW-Authenticate"] = exc.headers["WWW-Authenticate"]
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "correlation_id": correlation_id,
                "detail": {},
            }
        },
        headers=headers,
    )


cors_origins = [
    origin.strip() for origin in get_settings().cors_allowed_origins.split(",") if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-Correlation-ID",
        "X-Organization-ID",
        "X-ACLI-Ingestion-Key",
        "X-Turnstile-Token",
    ],
)

# Middleware order matters: outer middleware runs first on request, last on response.
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(TenantContextMiddleware)
app.include_router(organizations_router)
app.include_router(auth_router)
app.include_router(memberships_router)
app.include_router(communications_router)
app.include_router(ingestion_keys_router)
app.include_router(work_items_router)
app.include_router(approvals_router)
app.include_router(dashboard_router)


@app.get("/health", tags=["health"])
async def health(request: Request) -> JSONResponse:
    """Health endpoint.

    Returns application status and configuration identity without touching
    dependency services. `/ready` performs the database connectivity check.
    """
    settings = get_settings()
    return JSONResponse(
        content={
            "status": "ok",
            "service": settings.app_name,
            "version": settings.api_version,
            "env": settings.app_env,
            "correlation_id": getattr(request.state, "correlation_id", None),
        }
    )


@app.get("/ready", tags=["health"])
async def readiness(request: Request) -> JSONResponse:
    """Report readiness only when the configured database accepts queries."""
    try:
        await init_db()
    except Exception as exc:
        logger.error("readiness_check_failed", error_type=type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "correlation_id": getattr(request.state, "correlation_id", None),
            },
        )
    return JSONResponse(
        content={
            "status": "ready",
            "correlation_id": getattr(request.state, "correlation_id", None),
        }
    )


@app.get("/", tags=["health"])
async def root() -> JSONResponse:
    return JSONResponse(
        content={
            "service": "acli",
            "name": "Agentic Communication & Lead Intelligence Platform",
            "version": get_settings().api_version,
            "docs": "/docs",
            "health": "/health",
        }
    )
