"""
Driver Set Database Connection Utility.

Provides dynamic database connection creation for driver sets.
"""

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import DriverSet


class DriverSetConnectionManager:
    """
    Manages dynamic database connections for driver sets.

    Creates temporary async engines and sessions for querying
    data from driver set specified databases.
    """

    @staticmethod
    async def get_session(driver_set: DriverSet) -> AsyncGenerator[AsyncSession, None]:
        """
        Create an async session for the given driver set.

        Args:
            driver_set: Driver set configuration

        Yields:
            AsyncSession connected to the driver set's database

        Example:
            async with DriverSetConnectionManager.get_session(driver_set) as session:
                result = await session.execute(select(Transaction))
        """
        # Create temporary engine for this driver set
        engine = create_async_engine(
            driver_set.connection_string,
            echo=False,
            pool_pre_ping=True,  # Verify connections before using
            pool_size=5,
            max_overflow=10,
        )

        # Create session factory
        async_session = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

        # Create and yield session
        async with async_session() as session:
            try:
                yield session
            finally:
                await session.close()

        # Cleanup engine
        await engine.dispose()

    @staticmethod
    async def execute_query(
        driver_set: DriverSet,
        query_func,
    ):
        """
        Execute a query function using a driver set connection.

        Args:
            driver_set: Driver set configuration
            query_func: Async function that takes a session and returns result

        Returns:
            Result from the query function

        Example:
            async def my_query(session):
                return await session.execute(select(Transaction))

            result = await DriverSetConnectionManager.execute_query(
                driver_set, my_query
            )
        """
        async for session in DriverSetConnectionManager.get_session(driver_set):
            return await query_func(session)
