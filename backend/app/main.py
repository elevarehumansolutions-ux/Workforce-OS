"""FastAPI application entry point for the Elevare platform.

Configures middleware, exception handlers, and mounts all API routers.
The ``lifespan`` context manager handles startup (logging, DB ping) and
shutdown (engine disposal).
"""

import logging
from contextlib import asynccontextmanager

import redis.asyncio as aioredis
# import sentry_sdk
from fastapi import FastAPI
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
# from slowapi import _rate_limit_exceeded_handler
# from slowapi.errors import RateLimitExceeded
# from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import text

import app.core.model_registry  # noqa: F401
from app.core.config import settings
from app.core.database import engine
from app.modules.auth.router import router as auth_router
from app.modules.tenancy_identity.router import router as tenancy_identity_router
from app.modules.audit_and_notification.router import router as audit_and_notification_router
from app.modules.organization.router import router as organization_router
from app.modules.business_dna.router import router as business_dna_router
from app.modules.okrs.router import router as okrs_router
from app.modules.kpis.router import router as kpis_router
from app.modules.ai.router import router as ai_router
from app.modules.blueprint.router import router as blueprint_router
from app.modules.attendance.router import router as attendance_router
from app.modules.tasks.router import router as tasks_router
from app.modules.workflow.listeners import register_listeners as register_workflow_listeners
from app.modules.scoring.listeners import register_listeners as register_scoring_listeners
from app.modules.scoring.router import router as scoring_router
from app.modules.workflow.router import router as workflow_router
from app.modules.triage.router import router as triage_router
from app.modules.removal.router import router as removal_router

# Initialise Sentry before anything else
# if settings.sentry_dsn:
#     sentry_sdk.init(
#         dsn=settings.sentry_dsn,
#         environment=settings.environment,
#         release=settings.app_version,
#         traces_sample_rate=0.2,
#         profiles_sample_rate=0.1,
#     )
from app.core.exception_handler import (
    handle_generic_exception,
    handle_http_exception,
    handle_platform_exception,
    handle_pydantic_validation_error,
)
from app.core.exceptions import PlatformError
# from app.core.limiter import limiter
from app.core.logging import configure_logging
from app.core.middleware import RequestLoggingMiddleware, SecurityHeadersMiddleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events.

    Performs initialization (logging, connection pings) on startup and
    cleanup (session disposal) on shutdown.

    Args:
    ----
        app: The current FastAPI instance.

    Yields:
    ------
        None: Control to the application until shutdown.

    """
    configure_logging(log_level="DEBUG" if settings.debug else "INFO")

    # Startup
    logger.info(
        "Starting Elevare Workforce OS API",
        extra={"environment": settings.environment, "version": settings.app_version},
    )

    # Verify database connection — fail fast: an app that starts "successfully"
    # without a reachable database just defers the failure to the first
    # request, which is a more confusing place to discover it.
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("Database connection verified")
    except Exception:
        logger.error("Database connection failed", exc_info=True)
        raise

    # Verify redis connection
    try:
        async with aioredis.from_url(settings.redis_url) as redis_client:
            await redis_client.ping()
            await redis_client.aclose()
            logger.info("Redis connection verified")
    except Exception:
        logger.error("Redis connection failed", exc_info=True)
        raise

    yield

    # Shutdown
    logger.info("Shutting down %s", settings.app_name)
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
)

# ---- Rate limiter state ----
# app.state.limiter = limiter

# ---- Global Middleware ----
# app.add_middleware(SlowAPIMiddleware)  # must be before other middleware
app.add_middleware(SecurityHeadersMiddleware, environment=settings.environment)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
)

# ---- Exception Handlers ----

app.add_exception_handler(PlatformError, handle_platform_exception)
app.add_exception_handler(RequestValidationError, handle_pydantic_validation_error)
app.add_exception_handler(HTTPException, handle_http_exception)
app.add_exception_handler(Exception, handle_generic_exception)
# app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.api_route(
    "/health",
    methods=["GET", "HEAD"],
    tags=["system"],
)
async def health_check():
    """Report service health, including a live database connectivity check.

    Returns HTTP 200 with ``database: "ok"`` when a ``SELECT 1`` against the
    configured database succeeds, or HTTP 503 with ``database:
    "unreachable"`` otherwise.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        logger.error("Health check: database unreachable", exc_info=True)
        db_ok = False

    return JSONResponse(
        status_code=200 if db_ok else 503,
        content={
            "status": "ok" if db_ok else "error",
            "database": "ok" if db_ok else "unreachable",
            "version": settings.app_version,
            "environment": settings.environment,
        },
    )


# ---- Routers ----

app.include_router(auth_router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(tenancy_identity_router, prefix="/api/v1", tags=["memberships"])
app.include_router(audit_and_notification_router, prefix="/api/v1", tags=["audit-log", "notifications"])
# Before the organization router: /employees/leaderboard must not be read as /employees/{employee_id}.
app.include_router(scoring_router, prefix="/api/v1", tags=["scoring"])
app.include_router(organization_router, prefix="/api/v1", tags=["org-structure"])
app.include_router(business_dna_router, prefix="/api/v1", tags=["business-dna"])
app.include_router(okrs_router, prefix="/api/v1", tags=["okrs"])
app.include_router(kpis_router, prefix="/api/v1", tags=["kpis"])
app.include_router(ai_router, prefix="/api/v1", tags=["ai-suggestions"])
app.include_router(blueprint_router, prefix="/api/v1", tags=["blueprint"])
app.include_router(attendance_router, prefix="/api/v1", tags=["attendance"])
app.include_router(tasks_router, prefix="/api/v1", tags=["tasks"])
app.include_router(workflow_router, prefix="/api/v1", tags=["workflow"])
app.include_router(triage_router, prefix="/api/v1", tags=["triage"])
app.include_router(removal_router, prefix="/api/v1", tags=["removal"])

# Let the Workflow module hear about completed and cancelled tasks (it creates
# the next step's task). Tasks are only completed or cancelled through the API
# today; if a background job ever does it, it must call this too.
register_workflow_listeners()
# The KPI module announces a saved result; Scoring refreshes the department figures at once.
register_scoring_listeners()
