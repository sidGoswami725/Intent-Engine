"""
api/routes/health.py

GET /health — liveness probe.

Returns the current health status and active model information.
No business logic here — just status + configuration metadata.
"""

from fastapi import APIRouter

from api.schemas.response import HealthResponse
from api.utils.config import get_settings

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness probe",
    description="Returns HTTP 200 with service status. Used by load balancers and Docker health checks.",
    tags=["health"],
)
def health_check() -> HealthResponse:
    """Check that the service is running and return the active model info."""
    settings = get_settings()
    if settings.llm_provider == "bedrock":
        import os
        model = os.getenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
    elif settings.llm_provider == "ollama":
        model = settings.ollama_model
    else:
        model = settings.qwen_model_name
    return HealthResponse(
        status="healthy",
        provider=settings.llm_provider,
        model=model,
    )
