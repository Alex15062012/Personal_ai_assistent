"""Settings endpoints."""

from app.config import settings as app_settings
from app.schemas.settings import SettingsRead, SettingsUpdate
from fastapi import APIRouter

router = APIRouter()


@router.get("/", response_model=SettingsRead)
async def get_settings():
    """Get current AI settings."""
    return SettingsRead(
        model=app_settings.AI_MODEL,
        max_tokens=app_settings.MAX_TOKENS,
        temperature=app_settings.TEMPERATURE,
        proxy_api_base_url=app_settings.PROXY_API_BASE_URL,
        has_api_key=bool(app_settings.PROXY_API_KEY and app_settings.PROXY_API_KEY != "your_proxyapi_key_here"),
    )


@router.patch("/", response_model=SettingsRead)
async def update_settings(data: SettingsUpdate):
    """Update AI settings (in production, store in database)."""
    # Note: In a full implementation, these would be persisted to the database
    # For now, we validate and return the updated values
    return SettingsRead(
        model=data.model,
        max_tokens=data.max_tokens,
        temperature=data.temperature,
        proxy_api_base_url=data.proxy_api_base_url,
        has_api_key=bool(app_settings.PROXY_API_KEY),
    )
