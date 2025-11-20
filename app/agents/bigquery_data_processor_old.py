"""
BigQuery Data Processor Agent.

Fetches and preprocesses transaction data from BigQuery.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import BaseAgent
from app.core.bigquery_client import BigQueryClientManager
from app.models import DriverSet
from app.schemas.feature_engineering import TransactionData, WorkflowState


class BigQueryDataProcessorAgent(BaseAgent):
    """
    Agent responsible for fetching and processing transaction data from BigQuery.

    This agent queries BigQuery for transactions matching the criteria
    and prepares them for feature engineering.

    Features:
    - Partition filtering for cost optimization
    - Query result caching
    - Parameterized queries for security
    """

    def __init__(self, llm: Any, db: AsyncSession):
        """
        Initialize the BigQuery Data Processor Agent.

        Args:
            llm: Language model (not used for this agent, but kept for consistency)
            db: Database session for app database (DriverSet lookups)
        """
        super().__init__(llm, "BigQueryDataProcessor")
        self.db = db

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Fetch and process transaction data from BigQuery.

        Args:
            state: Current workflow state

        Returns:
            State updates with processed data
        """
        self.log(
            f"Processing BigQuery data for market={state.request.market}, "
            f"driver_set={state.request.driver_set_name}"
        )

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

            if driver_set.type != "bigquery":
                return {
                    "errors": [
                        f"Driver set '{state.request.driver_set_name}' is not a BigQuery driver (type={driver_set.type})"
                    ],
                    "current_agent": self.name,
                }

            self.log(
                f"Using BigQuery driver set: {driver_set.name} -> {driver_set.database_name}.{driver_set.schema_name}"
            )

            # Create BigQuery client using helper properties for explicit field mappings
            bq_client = BigQueryClientManager(
                project_id=driver_set.project_id,
                dataset=driver_set.dataset,
                credentials_path=driver_set.credentials_path,
            )

            # Ensure dataset exists
            bq_client.create_dataset_if_not_exists()

            # Build SQL query with explicit JOINs
            # Use partition filtering on transaction_date for cost optimization
            query = f"""
                SELECT
                    t.id,
                    t.transaction_code,
                    t.amount,
                    t.quantity,
                    t.transaction_date,
                    t.payment_method,
                    t.status,
                    t.risk_score,
                    t.is_fraudulent,
                    t.customer_id,
                    t.merchant_id,
                    t.product_id,
                    t.market_id,
                    m.code as market_code
                FROM `{driver_set.database_name}.{driver_set.schema_name}.transactions` t
                JOIN `{driver_set.database_name}.{driver_set.schema_name}.markets` m
                    ON t.market_id = m.id
                WHERE
                    m.code = @market
                    AND t.transaction_date >= @start_date
                    AND t.transaction_date <= @end_date
                ORDER BY t.transaction_date DESC
                LIMIT 5000
            """

            # Execute query with parameters
            params = {
                "market": state.request.market,
                "start_date": state.request.start_date,
                "end_date": state.request.end_date,
            }

            self.log(
                f"Querying BigQuery with params: market={params['market']}, "
                f"date_range={params['start_date']} to {params['end_date']}"
            )

            rows = bq_client.execute_query(query, params, use_cache=True)

            if not rows:
                return {
                    "errors": [
                        f"No transactions found for market {state.request.market}"
                    ],
                    "current_agent": self.name,
                }

            self.log(f"Retrieved {len(rows)} transactions from BigQuery")

            # Convert BigQuery results to standard format
            raw_transactions = [
                {
                    "id": row["id"],
                    "transaction_code": row["transaction_code"],
                    "amount": float(row["amount"]),
                    "quantity": row["quantity"],
                    "transaction_date": (
                        row["transaction_date"].isoformat()
                        if isinstance(row["transaction_date"], datetime)
                        else row["transaction_date"]
                    ),
                    "payment_method": row["payment_method"],
                    "status": row["status"],
                    "risk_score": (
                        float(row["risk_score"]) if row.get("risk_score") else None
                    ),
                    "is_fraudulent": row["is_fraudulent"],
                    "customer_id": row["customer_id"],
                    "merchant_id": row["merchant_id"],
                    "product_id": row["product_id"],
                }
                for row in rows
            ]

            # Calculate summary statistics
            total_amount = sum(row["amount"] for row in rows)
            unique_customers = len(set(row["customer_id"] for row in rows))
            unique_merchants = len(set(row["merchant_id"] for row in rows))
            unique_products = len(set(row["product_id"] for row in rows))

            # Extract dates for date range
            dates = [
                row["transaction_date"]
                if isinstance(row["transaction_date"], datetime)
                else datetime.fromisoformat(
                    row["transaction_date"].replace("Z", "+00:00")
                )
                for row in rows
            ]

            data_summary = TransactionData(
                total_transactions=len(rows),
                total_amount=Decimal(str(total_amount)),
                unique_customers=unique_customers,
                unique_merchants=unique_merchants,
                unique_products=unique_products,
                date_range=(min(dates), max(dates)),
            )

            self.log(
                f"Processed {len(rows)} transactions, "
                f"total amount: ${total_amount:,.2f}"
            )
            self.log(
                f"Statistics: {unique_customers} customers, "
                f"{unique_merchants} merchants, {unique_products} products"
            )

            return {
                "data_summary": data_summary,
                "raw_transactions": raw_transactions,
                "current_agent": self.name,
            }

        except Exception as e:
            self.log(f"❌ Error processing BigQuery data: {e}")
            import traceback

            traceback.print_exc()
            return {
                "errors": [f"BigQuery data processing error: {str(e)}"],
                "current_agent": self.name,
            }
