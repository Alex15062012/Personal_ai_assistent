"""Alembic configuration for database migrations."""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings as app_settings
from app.database import engine
from app.models.base import Base
from alembic.config import Config

alembic_cfg = Config("alembic.ini")
alembic_cfg.set_main_option("sqlalchemy.url", app_settings.DATABASE_URL_SYNC)

target_metadata = Base.metadata
