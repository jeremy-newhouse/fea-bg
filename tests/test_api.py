"""
API endpoint tests.

Tests for the FastAPI endpoints.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_root_endpoint(client: AsyncClient):
    """Test the root endpoint."""
    response = await client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "version" in data


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    """Test the health check endpoint."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"


@pytest.mark.asyncio
async def test_database_stats_endpoint(client: AsyncClient):
    """Test the database stats endpoint."""
    response = await client.get("/api/v1/database/stats")
    assert response.status_code == 200
    data = response.json()
    assert "transactions" in data
    assert "customers" in data


@pytest.mark.asyncio
async def test_markets_endpoint(client: AsyncClient):
    """Test the markets endpoint."""
    response = await client.get("/api/v1/database/markets")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


@pytest.mark.asyncio
async def test_feature_engineering_health(client: AsyncClient):
    """Test the feature engineering health endpoint."""
    response = await client.get("/api/v1/feature-engineering/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
