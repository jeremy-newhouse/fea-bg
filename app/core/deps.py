"""
Dependency injection for FastAPI.

Provides common dependencies for route handlers.
"""

from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

# Re-export get_db for convenience
__all__ = ["get_db"]
