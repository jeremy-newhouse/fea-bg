"""
Database API router.

Provides endpoints for database management and statistics.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db
from app.models import Transaction, Customer, Merchant, Product, Market

router = APIRouter(prefix="/api/v1/database", tags=["database"])


@router.get("/stats", status_code=200)
async def get_database_stats(
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """
    Get database statistics.

    Returns:
        Statistics about the database contents
    """
    # Count all entities
    transaction_count = await db.scalar(select(func.count(Transaction.id)))
    customer_count = await db.scalar(select(func.count(Customer.id)))
    merchant_count = await db.scalar(select(func.count(Merchant.id)))
    product_count = await db.scalar(select(func.count(Product.id)))
    market_count = await db.scalar(select(func.count(Market.id)))

    return {
        "transactions": transaction_count or 0,
        "customers": customer_count or 0,
        "merchants": merchant_count or 0,
        "products": product_count or 0,
        "markets": market_count or 0,
    }


@router.get("/markets", status_code=200)
async def get_markets(
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, str]]:
    """
    Get available markets.

    Returns:
        List of markets
    """
    result = await db.execute(
        select(Market).where(Market.is_active == True)
    )
    markets = result.scalars().all()

    return [
        {
            "code": m.code,
            "name": m.name,
            "currency": m.currency,
        }
        for m in markets
    ]
