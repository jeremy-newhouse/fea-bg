"""
Model tests.

Tests for SQLAlchemy models.
"""

import pytest
from datetime import datetime
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Customer, Market, Merchant, Product, Transaction


@pytest.mark.asyncio
async def test_create_market(test_db: AsyncSession):
    """Test creating a market."""
    market = Market(
        code="US",
        name="United States",
        currency="USD",
        timezone="America/New_York",
        is_active=True,
    )

    test_db.add(market)
    await test_db.commit()
    await test_db.refresh(market)

    assert market.id is not None
    assert market.code == "US"
    assert market.created_at is not None


@pytest.mark.asyncio
async def test_create_customer(test_db: AsyncSession):
    """Test creating a customer."""
    customer = Customer(
        customer_code="CUST001",
        email="test@example.com",
        first_name="John",
        last_name="Doe",
        country="United States",
        is_active=True,
    )

    test_db.add(customer)
    await test_db.commit()
    await test_db.refresh(customer)

    assert customer.id is not None
    assert customer.email == "test@example.com"


@pytest.mark.asyncio
async def test_create_product(test_db: AsyncSession):
    """Test creating a product."""
    product = Product(
        sku="SKU001",
        name="Test Product",
        category="Electronics",
        price=Decimal("99.99"),
        is_active=True,
    )

    test_db.add(product)
    await test_db.commit()
    await test_db.refresh(product)

    assert product.id is not None
    assert product.price == Decimal("99.99")
