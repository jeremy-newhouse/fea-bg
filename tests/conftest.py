"""
Pytest configuration and fixtures.

Provides common test fixtures and configuration.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.main import app
from app.models.base import Base
from app.core.database import get_db


@pytest.fixture
async def test_db():
    """
    Create a test database session.

    Yields:
        AsyncSession: Test database session
    """
    # Create in-memory SQLite database for testing
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=NullPool,
    )

    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Create session
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session

    # Cleanup
    await engine.dispose()


@pytest.fixture
async def client(test_db):
    """
    Create a test client.

    Args:
        test_db: Test database session

    Yields:
        AsyncClient: Test HTTP client
    """
    # Override the database dependency
    app.dependency_overrides[get_db] = lambda: test_db

    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac

    # Clear overrides
    app.dependency_overrides.clear()
