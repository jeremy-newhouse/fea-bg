"""
Feature Store Database Connection Utility.

Provides connection management for the feature store database.
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings


class FeatureStoreConnectionManager:
    """
    Manages database connections for the feature store.

    Creates async engines and sessions for the fea_store database.
    """

    _engine = None
    _session_maker = None

    @classmethod
    def initialize(cls):
        """
        Initialize the feature store connection pool.

        Creates a shared engine and session maker for the feature store database.
        """
        if cls._engine is None:
            cls._engine = create_async_engine(
                str(settings.feature_store_url),  # Convert PostgresDsn to string
                echo=False,
                pool_pre_ping=True,  # Verify connections before using
                pool_size=5,
                max_overflow=10,
            )

            cls._session_maker = async_sessionmaker(
                cls._engine,
                class_=AsyncSession,
                expire_on_commit=False,
            )

    @classmethod
    async def get_session(cls) -> AsyncGenerator[AsyncSession, None]:
        """
        Get an async session for the feature store database.

        Yields:
            AsyncSession connected to the feature store database

        Example:
            async with FeatureStoreConnectionManager.get_session() as session:
                result = await session.execute(select(FeaturePack))
        """
        # Ensure initialization
        if cls._session_maker is None:
            cls.initialize()

        async with cls._session_maker() as session:
            try:
                yield session
            finally:
                await session.close()

    @classmethod
    async def dispose(cls):
        """
        Dispose of the feature store connection pool.

        Should be called on application shutdown.
        """
        if cls._engine is not None:
            await cls._engine.dispose()
            cls._engine = None
            cls._session_maker = None
