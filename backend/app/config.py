"""Application configuration loaded from environment variables."""

from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Global application settings."""

    # --- Server ---
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    DEBUG: bool = False

    # --- Database ---
    DATABASE_URL: str = "postgresql+asyncpg://aiuser:aipassword@localhost:5432/ai_assistant"
    DATABASE_URL_SYNC: str = "postgresql+psycopg2://aiuser:aipassword@localhost:5432/ai_assistant"

    # --- ProxyAPI (OpenAI-Compatible) ---
    PROXY_API_BASE_URL: str = "https://api.proxyapi.ru/v1"
    PROXY_API_KEY: str = ""
    AI_MODEL: str = "gpt-4o"
    MAX_TOKENS: int = 4096
    TEMPERATURE: float = 0.7
    TIMEOUT: int = 120

    # --- File Storage ---
    UPLOAD_DIR: Path = Path("./uploads")
    MAX_FILE_SIZE_MB: int = 50
    ALLOWED_EXTENSIONS: str = (
        ".pdf,.doc,.docx,.txt,.rtf,.md,.xlsx,.xls,.csv,.png,.jpg,.jpeg,.webp"
    )

    # --- Python Executor ---
    PYTHON_EXECUTOR_IMAGE: str = "ai-assistant-python-sandbox:latest"
    PYTHON_EXECUTOR_TIMEOUT: int = 30
    PYTHON_EXECUTOR_MEMORY_LIMIT: str = "512m"
    PYTHON_EXECUTOR_CPU_LIMIT: float = 0.5
    PYTHON_EXECUTOR_FALLBACK_ENABLED: bool = True  # Fallback to restricted exec if Docker unavailable

    # --- Authentication ---
    AUTH_ENABLED: bool = True
    AUTH_SECRET_KEY: str = "change-me-to-a-long-random-secret-key-at-least-32-chars"
    AUTH_TOKEN_EXPIRE_MINUTES: int = 480  # 8 hours
    AUTH_ADMIN_USERNAME: str = "admin"
    AUTH_ADMIN_PASSWORD_HASH: str = ""  # Set via setup command or env
    # Runtime state file for password changes (MUST NOT be inside UPLOAD_DIR)
    AUTH_STATE_FILE: str = "./auth_state.json"

    # --- Security ---
    SECRET_KEY: str = "change-me-to-a-random-secret-key"
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000"
    RATE_LIMIT_REQUESTS: int = 60
    RATE_LIMIT_WINDOW: int = 60  # seconds

    # --- Context Management ---
    MAX_CONTEXT_MESSAGES: int = 50
    CONTEXT_SUMMARIZATION_THRESHOLD: int = 20
    # After this many stored messages the UI/assistant suggests a new branch.
    CONVERSATION_BRANCH_THRESHOLD: int = 30
    # How many ancestor summaries to inject into a branched chat.
    CONVERSATION_MEMORY_DEPTH: int = 3

    # --- Agent (multi-round Tool Calling) ---
    AGENT_MAX_ROUNDS: int = 5           # max model<->tools iterations
    AGENT_MAX_TOOL_CALLS: int = 12      # max total tool executions per request
    AGENT_TIMEOUT: int = 120            # wall-clock seconds for the whole loop
    AGENT_TOKEN_BUDGET: int = 60000     # cumulative total_tokens budget
    AGENT_MAX_REPEAT: int = 2           # identical (tool+args) calls allowed

    @property
    def allowed_extensions_set(self) -> set[str]:
        return {ext.strip() for ext in self.ALLOWED_EXTENSIONS.split(",")}

    @property
    def allowed_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",")]

    @field_validator("PROXY_API_KEY")
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        if not v or v == "your_proxyapi_key_here":
            raise ValueError("PROXY_API_KEY must be set to a valid ProxyAPI key")
        return v

    @field_validator("AUTH_SECRET_KEY")
    @classmethod
    def validate_auth_secret_key(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("AUTH_SECRET_KEY must be at least 32 characters long")
        return v

    @field_validator("SECRET_KEY")
    @classmethod
    def validate_secret_key(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long")
        return v

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"  # tolerate unrelated keys present in .env


settings = Settings()
