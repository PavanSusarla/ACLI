"""ACLI FastAPI application.

Runtime entry point for the API process. Registers middleware, routers, and
health endpoints. Mounted by uvicorn in development and by the API Docker
image in production.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.middleware.error_handler import ErrorHandlerMiddleware
from api.middleware.tenant import TenantContextMiddleware
from core.config import get_settings
from core.logging import configure_logging, get_logger

configure_logging(log_level=get_settings().log_level)
logger = get_logger("acli.api")

app = FastAPI(
    title="ACLI - Agentic Communication & Lead Intelligence Platform",
    description="Multi-tenant B2B SaaS that transforms business communications into "
    "evidence-backed, auditable work items.",
    version=get_settings().api_version,
)

# Middleware order matters: outer middleware runs first on request, last on response.
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(TenantContextMiddleware)


@app.get("/health", tags=["health"])
async def health(request: Request) -> JSONResponse:
    """Health endpoint.

    Returns application status and configuration identity. Does not touch the
    database (a separate /ready endpoint can check DB connectivity once
    migrations run).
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
