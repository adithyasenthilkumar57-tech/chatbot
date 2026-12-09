"""ECHO FastAPI Application Entrypoint."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    auth,
    characters,
    chat,
    files,
    integrations,
    memory,
    projects,
    settings as settings_router,
    tasks,
    tools,
    usage,
    vision,
    voice,
)
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import AsyncSessionLocal, init_db_models
from app.services.seed import seed_builtin_characters


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    await init_db_models()
    async with AsyncSessionLocal() as db:
        await seed_builtin_characters(db)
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


@app.get("/health")
@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "echo-backend",
        "env": app_settings.echo_env,
        "default_model": app_settings.gemini_model,
        "live_model": app_settings.gemini_live_model,
        "gemini_env_key_present": bool(app_settings.active_gemini_api_key),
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
