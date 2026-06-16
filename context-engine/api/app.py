"""
api/app.py

FastAPI application factory.

This is the entry point for the Context Engine microservice.
Start with:
    uvicorn api.app:app --reload --host 0.0.0.0 --port 8000
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes.calendar import router as calendar_router
from api.routes.extract import router as extract_router
from api.routes.health import router as health_router
from api.routes.intent import router as intent_router
from api.routes.link import router as link_router
from api.utils.config import get_settings
from api.utils.logger import get_logger

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan handler.

    Startup: Eagerly initialise the LLM provider so the first request
             does not bear the cold-start cost.
    Shutdown: Log graceful shutdown.
    """
    settings = get_settings()
    model_display = settings.ollama_model
    if settings.llm_provider == "bedrock":
        import os
        model_display = os.getenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
    elif settings.llm_provider == "qwen":
        model_display = settings.qwen_model_name

    log.info(
        "context_engine_starting",
        env=settings.app_env,
        provider=settings.llm_provider,
        model=model_display,
    )

    # Eagerly resolve the provider (triggers model load for Qwen)
    try:
        from api.services.llm.provider_factory import get_provider
        get_provider()
        log.info("provider_ready")
    except Exception as exc:
        log.warning("provider_init_warning", error=str(exc))
        # Non-fatal: service still starts, first request will surface the error

    yield

    log.info("context_engine_shutdown")


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Context Engine",
        description=(
            "An independent microservice that infers shopping intent "
            "from contextual signals (browser, calendar, etc.) "
            "using open-source LLMs via Ollama or HuggingFace."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    # Restrict in production by setting allowed origins explicitly
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.app_env != "production" else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    app.include_router(health_router)
    app.include_router(extract_router, prefix="/extract", tags=["extract"])
    app.include_router(calendar_router, prefix="/extract", tags=["extract"])
    app.include_router(link_router, prefix="/extract", tags=["extract"])
    app.include_router(intent_router, tags=["intent"])

    return app


app = create_app()