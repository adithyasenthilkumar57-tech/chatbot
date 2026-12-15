"""ECHO FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api.v1 import (
    agent,
    auth,
    characters,
    chat,
    desktop_agent,
    files,
    integrations,
    knowledge,
    memory,
    projects,
    settings as settings_router,
    system,
    tasks,
    tools,
    trust_foundation,
    usage,
    vision,
    voice,
)
from app.core.config import IS_VERCEL, get_settings
from app.core.logging import configure_logging
from app.database.session import AsyncSessionLocal, ensure_db_ready, init_db_models, safe_ensure_db_ready
from app.services.seed import seed_builtin_characters

logger = logging.getLogger("echo.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    ok, db_err = await safe_ensure_db_ready()
    if not ok:
        logger.warning("ECHO startup database check deferred: %s", db_err)
    yield


app = FastAPI(
    title="ECHO Living AI Companion API",
    version="1.0.0",
    description="Backend API powering ECHO — Living AI Companion backed by Google Gemini.",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app_settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(_request: Request, _exc: IntegrityError):
    return JSONResponse(
        status_code=409,
        content={"detail": "A conflicting record already exists."},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled backend exception: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "detail": (
                f"Backend error ({type(exc).__name__}). Verify database connectivity and backend logs."
            )
        },
    )


@app.get("/health")
@app.get("/api/health")
async def health():
    db_ok, db_err = await safe_ensure_db_ready()
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "echo-backend",
        "env": app_settings.echo_env,
        "is_vercel": IS_VERCEL,
        "database_backend": "postgresql" if app_settings.is_postgres else "sqlite",
        "database_ready": db_ok,
        "database_error": db_err,
        "vercel_ephemeral_sqlite_warning": bool(IS_VERCEL and not app_settings.is_postgres),
        "default_provider": get_settings().ai_primary_provider,
        "default_groq_model": get_settings().groq_model,
        "default_model": app_settings.gemini_model,
        "live_model": app_settings.gemini_live_model,
        "groq_env_key_present": bool(get_settings().active_groq_api_key),
        "gemini_env_key_present": bool(get_settings().active_gemini_api_key),
    }


API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(settings_router.router, prefix=API_PREFIX)
app.include_router(characters.router, prefix=API_PREFIX)
app.include_router(chat.router, prefix=API_PREFIX)
app.include_router(voice.router, prefix=API_PREFIX)
app.include_router(vision.router, prefix=API_PREFIX)
app.include_router(memory.router, prefix=API_PREFIX)
app.include_router(tasks.router, prefix=API_PREFIX)
app.include_router(projects.router, prefix=API_PREFIX)
app.include_router(files.router, prefix=API_PREFIX)
app.include_router(tools.router, prefix=API_PREFIX)
app.include_router(integrations.router, prefix=API_PREFIX)
app.include_router(usage.router, prefix=API_PREFIX)
app.include_router(system.router, prefix=API_PREFIX)
app.include_router(agent.router, prefix=API_PREFIX)
app.include_router(knowledge.router, prefix=API_PREFIX)
app.include_router(desktop_agent.router, prefix=API_PREFIX)
app.include_router(trust_foundation.router, prefix=API_PREFIX)
