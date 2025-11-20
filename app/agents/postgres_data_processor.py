"""
PostgreSQL Data Processor Agent.

Fetches and preprocesses transaction data from PostgreSQL database.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import BaseAgent
from app.core.driver_connection import DriverSetConnectionManager
from app.models import DriverSet, Transaction
from app.schemas.feature_engineering import TransactionData, WorkflowState


class PostgresDataProcessorAgent(BaseAgent):
    """
    PostgreSQL-specific agent responsible for fetching and processing transaction data.

    This agent queries the PostgreSQL database for transactions matching the criteria
    and prepares them for feature engineering.
    """

    def __init__(self, llm: Any, db: AsyncSession):
        """
        Initialize the PostgreSQL Data Processor Agent.

        Args:
            llm: Language model (not used for this agent, but kept for consistency)
            db: Database session
        """
        super().__init__(llm, "PostgresDataProcessor")
        self.db = db

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Fetch and process transaction data.

        Args:
            state: Current workflow state

        Returns:
            State updates with processed data
        """
        self.log("=" * 60)
        self.log(
            f"STARTING: PostgreSQL Data Processing | Market: {state.request.market} | "
            f"Driver: {state.request.driver_set_name}"
        )
        self.log("=" * 60)

        try:
            # Fetch driver set configuration from app database
            driver_set_result = await self.db.execute(
                select(DriverSet).where(
                    DriverSet.name == state.request.driver_set_name
                )
            )
            driver_set = driver_set_result.scalar_one_or_none()

            if not driver_set:
                return {
                    "errors": [
                        f"Driver set '{state.request.driver_set_name}' not found"
                    ],
                    "current_agent": self.name,
                }

            if not driver_set.is_active:
                return {
                    "errors": [
                        f"Driver set '{state.request.driver_set_name}' is not active"
                    ],
                    "current_agent": self.name,
                }

            self.log(f"✓ Driver set loaded: {driver_set.name}")
            self.log(f"  Database: {driver_set.database_name}")

            # Use driver set connection to query data
            async for driver_session in DriverSetConnectionManager.get_session(
                driver_set
            ):
                self.log("")
                self.log("→ Executing query...")
                self.log(f"  Market: {state.request.market}")
                self.log(f"  Date Range: {state.request.start_date.date()} to {state.request.end_date.date()}")
                self.log(f"  Limit: 5,000 rows")

                # Build query for transactions
                query = (
                    select(Transaction)
                    .join(Transaction.market)
                    .where(
                        Transaction.market.has(code=state.request.market),
                        Transaction.transaction_date >= state.request.start_date,
                        Transaction.transaction_date <= state.request.end_date,
                    )
                    .limit(5000)  # Limit for POC
                )

                result = await driver_session.execute(query)
                transactions = result.scalars().all()

                if not transactions:
                    self.log("❌ No transactions found")
                    return {
                        "errors": [
                            f"No transactions found for market {state.request.market}"
                        ],
                        "current_agent": self.name,
                    }

                self.log(f"✓ Query complete: {len(transactions):,} rows retrieved")

                # Convert to dict format
                raw_transactions = [
                    {
                        "id": t.id,
                        "transaction_code": t.transaction_code,
                        "amount": float(t.amount),
                        "quantity": t.quantity,
                        "transaction_date": t.transaction_date.isoformat(),
                        "payment_method": t.payment_method,
                        "status": t.status,
                        "risk_score": float(t.risk_score) if t.risk_score else None,
                        "is_fraudulent": t.is_fraudulent,
                        "customer_id": t.customer_id,
                        "merchant_id": t.merchant_id,
                        "product_id": t.product_id,
                    }
                    for t in transactions
                ]

                # Calculate summary statistics
                total_amount = sum(t.amount for t in transactions)
                unique_customers = len(set(t.customer_id for t in transactions))
                unique_merchants = len(set(t.merchant_id for t in transactions))
                unique_products = len(set(t.product_id for t in transactions))
                dates = [t.transaction_date for t in transactions]

                data_summary = TransactionData(
                    total_transactions=len(transactions),
                    total_amount=Decimal(str(total_amount)),
                    unique_customers=unique_customers,
                    unique_merchants=unique_merchants,
                    unique_products=unique_products,
                    date_range=(min(dates), max(dates)),
                )

                self.log("")
                self.log("=" * 60)
                self.log("COMPLETE: PostgreSQL Data Processing")
                self.log(f"  Rows Processed: {len(transactions):,}")
                self.log(f"  Total Amount: ${total_amount:,.2f}")
                self.log(f"  Unique Customers: {unique_customers:,}")
                self.log(f"  Unique Merchants: {unique_merchants:,}")
                self.log(f"  Unique Products: {unique_products:,}")
                self.log(f"  Date Range: {min(dates).date()} to {max(dates).date()}")
                self.log("=" * 60)

                return {
                    "data_summary": data_summary,
                    "raw_transactions": raw_transactions,
                    "current_agent": self.name,
                }

        except Exception as e:
            self.log(f"❌ Error processing PostgreSQL data: {e}")
            import traceback
            traceback.print_exc()
            return {
                "errors": [f"Data processing error: {str(e)}"],
                "current_agent": self.name,
            }
