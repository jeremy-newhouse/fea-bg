"""
BigQuery Data Processor Agent (Optimized Version).

Fetches and preprocesses transaction data from BigQuery with support for:
- Parallel chunk processing for large datasets
- Temporary table storage for memory efficiency
- Dynamic query optimization based on data volume
- Backward compatibility with simple query path
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from google.cloud import bigquery

from app.agents.base import BaseAgent
from app.core.bigquery_client import BigQueryClientManager
from app.models import DriverSet
from app.schemas.feature_engineering import TransactionData, WorkflowState
from app.utils.parallel_executor import ParallelExecutor, chunk_params_factory


class BigQueryDataProcessorAgent(BaseAgent):
    """
    Agent responsible for fetching and processing transaction data from BigQuery.

    Supports two execution paths:
    1. Simple path (backward compatible): Single query with LIMIT
    2. Optimized path: Parallel chunk processing with temp table storage

    Features:
    - Parallel chunk execution for large datasets
    - Temporary table storage (memory efficient)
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

        Execution path depends on optimization_metadata:
        - If present: Use parallel chunk processing with temp table
        - If absent: Use simple single-query path (backward compatible)

        Args:
            state: Current workflow state

        Returns:
            State updates with processed data
        """
        self.log("=" * 60)
        self.log(
            f"STARTING: BigQuery Data Processing | Market: {state.request.market} | "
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

            if driver_set.type != "bigquery":
                return {
                    "errors": [
                        f"Driver set '{state.request.driver_set_name}' is not a BigQuery driver (type={driver_set.type})"
                    ],
                    "current_agent": self.name,
                }

            self.log(f"✓ Driver set loaded: {driver_set.name}")
            self.log(f"  Project: {driver_set.database_name}")
            self.log(f"  Dataset: {driver_set.schema_name}")

            # Create BigQuery client
            bq_client = BigQueryClientManager(
                project_id=driver_set.project_id,
                dataset=driver_set.dataset,
                credentials_path=driver_set.credentials_path,
            )

            # Ensure dataset exists
            bq_client.create_dataset_if_not_exists()

            # Check execution path
            if state.optimization_metadata and state.optimization_metadata.should_proceed:
                # Optimized path: Parallel chunk processing
                self.log("")
                self.log(f"→ Execution Mode: OPTIMIZED (Parallel Chunks)")
                self.log(f"  Strategy: {state.optimization_metadata.optimization_strategy}")
                self.log(f"  Total Chunks: {len(state.optimization_metadata.chunks)}")
                self.log(f"  Estimated Rows: {state.optimization_metadata.total_rows_estimate:,}")
                self.log("")
                return await self._execute_optimized_path(
                    state, driver_set, bq_client.client
                )
            else:
                # Simple path: Single query (backward compatible)
                self.log("")
                self.log("→ Execution Mode: SIMPLE (Single Query)")
                self.log("  Limit: 5000 rows")
                self.log("")
                return await self._execute_simple_path(
                    state, driver_set, bq_client
                )

        except Exception as e:
            self.log(f"❌ Error processing BigQuery data: {e}")
            import traceback
            traceback.print_exc()
            return {
                "errors": [f"BigQuery data processing error: {str(e)}"],
                "current_agent": self.name,
            }

    async def _execute_simple_path(
        self,
        state: WorkflowState,
        driver_set: DriverSet,
        bq_client: BigQueryClientManager,
    ) -> dict[str, Any]:
        """
        Execute simple single-query path (backward compatible).

        Args:
            state: Workflow state
            driver_set: Driver set configuration
            bq_client: BigQuery client manager

        Returns:
            State updates with raw_transactions and data_summary
        """
        # Build SQL query with explicit JOINs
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

        self.log(f"→ Executing query...")
        self.log(f"  Market: {params['market']}")
        self.log(f"  Date Range: {params['start_date'].date()} to {params['end_date'].date()}")

        rows = bq_client.execute_query(query, params, use_cache=True)

        if not rows:
            self.log("❌ No transactions found")
            return {
                "errors": [
                    f"No transactions found for market {state.request.market}"
                ],
                "current_agent": self.name,
            }

        self.log(f"✓ Query complete: {len(rows):,} rows retrieved")

        # Convert BigQuery results to standard format
        raw_transactions = self._convert_rows_to_dict(rows)

        # Calculate summary statistics
        data_summary = self._calculate_summary(rows)

        self.log("")
        self.log("=" * 60)
        self.log(f"COMPLETE: Simple Path Processing")
        self.log(f"  Rows Processed: {len(rows):,}")
        self.log(f"  Total Amount: ${data_summary.total_amount:,.2f}")
        self.log(f"  Unique Customers: {data_summary.unique_customers:,}")
        self.log(f"  Unique Merchants: {data_summary.unique_merchants:,}")
        self.log("=" * 60)

        return {
            "data_summary": data_summary,
            "raw_transactions": raw_transactions,
            "current_agent": self.name,
        }

    async def _execute_optimized_path(
        self,
        state: WorkflowState,
        driver_set: DriverSet,
        bq_client: bigquery.Client,
    ) -> dict[str, Any]:
        """
        Execute optimized parallel chunk processing path.

        Processes data in parallel chunks and writes to temporary BigQuery table.

        Args:
            state: Workflow state with optimization_metadata
            driver_set: Driver set configuration
            bq_client: BigQuery client

        Returns:
            State updates with temp_table_name and data_summary
        """
        optimization_metadata = state.optimization_metadata

        # Create parallel executor
        executor = ParallelExecutor(bq_client, agent_name=self.name)

        # Execute chunks in parallel
        self.log(f"→ Starting parallel chunk execution...")
        self.log(f"  Max Concurrency: {executor.max_concurrency}")
        self.log(f"  Total Chunks: {len(optimization_metadata.chunks)}")
        self.log("")

        # Create parameter factory for this market
        def params_factory(chunk):
            return chunk_params_factory(chunk, state.request.market)

        # Execute all chunks (with progress logging)
        combined_results, updated_chunks = await executor.execute_chunks_parallel(
            chunks=optimization_metadata.chunks,
            query_params_fn=params_factory,
        )

        self.log("")
        self.log(f"✓ All chunks complete: {len(combined_results):,} total rows retrieved")

        # Update optimization metadata with actual row counts
        optimization_metadata.chunks = updated_chunks

        # Create temporary table name
        temp_table_name = f"temp_raw_data_{state.thread_id}"
        temp_table_id = f"{driver_set.database_name}.{driver_set.schema_name}.{temp_table_name}"

        # Write results to temporary BigQuery table
        self.log("")
        self.log(f"→ Writing to temporary table: {temp_table_name}")
        self.log(f"  Total Rows: {len(combined_results):,}")
        await self._write_to_temp_table(
            bq_client,
            temp_table_id,
            combined_results,
            driver_set,
        )

        # Calculate summary statistics from combined results
        data_summary = self._calculate_summary(combined_results)

        self.log("")
        self.log("=" * 60)
        self.log("COMPLETE: Optimized Path Processing")
        self.log(f"  Temp Table: {temp_table_name}")
        self.log(f"  Rows Processed: {len(combined_results):,}")
        self.log(f"  Total Amount: ${data_summary.total_amount:,.2f}")
        self.log(f"  Unique Customers: {data_summary.unique_customers:,}")
        self.log(f"  Unique Merchants: {data_summary.unique_merchants:,}")
        self.log(f"  Successful Chunks: {sum(1 for c in updated_chunks if c.status == 'completed')}/{len(updated_chunks)}")
        self.log("=" * 60)

        return {
            "data_summary": data_summary,
            "temp_table_name": temp_table_name,
            "optimization_metadata": optimization_metadata,  # Update with actual row counts
            "current_agent": self.name,
        }

    async def _write_to_temp_table(
        self,
        bq_client: bigquery.Client,
        table_id: str,
        rows: list[dict[str, Any]],
        driver_set: DriverSet,
    ) -> None:
        """
        Write rows to temporary BigQuery table.

        Args:
            bq_client: BigQuery client
            table_id: Fully qualified table ID
            rows: List of row dicts
            driver_set: Driver set configuration
        """
        # Define table schema
        schema = [
            bigquery.SchemaField("id", "STRING"),
            bigquery.SchemaField("transaction_code", "STRING"),
            bigquery.SchemaField("amount", "FLOAT64"),
            bigquery.SchemaField("quantity", "INT64"),
            bigquery.SchemaField("transaction_date", "TIMESTAMP"),
            bigquery.SchemaField("payment_method", "STRING"),
            bigquery.SchemaField("status", "STRING"),
            bigquery.SchemaField("risk_score", "FLOAT64"),
            bigquery.SchemaField("is_fraudulent", "BOOL"),
            bigquery.SchemaField("customer_id", "STRING"),
            bigquery.SchemaField("merchant_id", "STRING"),
            bigquery.SchemaField("product_id", "STRING"),
            bigquery.SchemaField("market_id", "STRING"),
            bigquery.SchemaField("market_code", "STRING"),
        ]

        # Create table
        table = bigquery.Table(table_id, schema=schema)
        table.expires = datetime.utcnow().replace(microsecond=0) + timedelta(hours=24)  # Expire after 24 hours

        try:
            bq_client.delete_table(table_id, not_found_ok=True)
        except Exception:
            pass

        table = bq_client.create_table(table)

        # Convert rows to serializable format
        serializable_rows = self._convert_rows_to_dict(rows)

        # Use parallel executor for PARALLEL batch insert (80-90% faster)
        executor = ParallelExecutor(bq_client, agent_name=self.name)
        await executor.execute_batch_insert_parallel(table_id, serializable_rows)

    def _convert_rows_to_dict(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Convert BigQuery rows to JSON-serializable format.

        Args:
            rows: Raw BigQuery result rows

        Returns:
            List of serializable dicts
        """
        return [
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
                "market_id": row.get("market_id", ""),
                "market_code": row.get("market_code", ""),
            }
            for row in rows
        ]

    def _calculate_summary(self, rows: list[dict[str, Any]]) -> TransactionData:
        """
        Calculate summary statistics from rows.

        Args:
            rows: Transaction rows

        Returns:
            TransactionData summary
        """
        total_amount = sum(float(row["amount"]) for row in rows)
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

        return TransactionData(
            total_transactions=len(rows),
            total_amount=Decimal(str(total_amount)),
            unique_customers=unique_customers,
            unique_merchants=unique_merchants,
            unique_products=unique_products,
            date_range=(min(dates), max(dates)),
        )
