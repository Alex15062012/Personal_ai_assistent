"""Pydantic schemas for settings."""

from pydantic import BaseModel, Field


class SettingsRead(BaseModel):
    model: str
    max_tokens: int
    temperature: float
    proxy_api_base_url: str
    has_api_key: bool


class SettingsUpdate(BaseModel):
    model: str = Field(..., min_length=1, max_length=200)
    max_tokens: int = Field(..., ge=1, le=128000)
    temperature: float = Field(..., ge=0.0, le=2.0)
    proxy_api_base_url: str = Field(..., min_length=1)
