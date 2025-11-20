"""
BigQuery Query Optimizer Agent.

Performs data sampling, profiling, and chunk planning for large-scale
BigQuery data processing. Determines optimal query strategy and fails
fast if dataset exceeds configured thresholds.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any
from dateutil.relativedelta import relativedelta

from google.cloud import bigquery
from langchain_core.language_models import BaseChatModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import BaseAgent
from app.core.bigquery_client import BigQueryClientManager
from app.core.config import settings
from app.models import DriverSet
from app.schemas.feature_engineering import (
    WorkflowState,
    OptimizationMetadata,
    ChunkMetadata,
)


class BigQueryQueryOptimizerAgent(BaseAgent):
    """
    Optimizes BigQuery queries for large-scale data processing.

    Responsibilities:
    1. Sample data to understand distribution
    2. Estimate total row count and bytes to scan
    3. Calculate optimal chunk boundaries (dynamic by row count)
    4. Generate query templates for parallel execution
    5. Fail fast if dataset exceeds configured thresholds
    """

    def __init__(self, llm: BaseChatModel, db: AsyncSession):
        """
        Initialize the Query Optimizer agent.

        Args:
            llm: Language model (not used, but required by BaseAgent)
            db: Database session for fetching driver set configuration
        """
        super().__init__(llm, name="BigQueryQueryOptimizer")
        self.db = db

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Execute query optimization and chunk planning.

        Args:
            state: Current workflow state

        Returns:
            Dictionary with optimization_metadata and should_proceed flag
        """
        date_range_days = (state.request.end_date - state.request.start_date).days
        self.log("=" * 60)
        self.log(
            f"STARTING: BigQuery Query Optimizer | Market: {state.request.market} | "
            f"Date Range: {date_range_days} days"
        )
        self.log("=" * 60)

        try:
            # PHASE 1: PRE-PROCESSING VALIDATION (fail-fast before any queries)
            self.log("")
            self.log("→ Phase 1: Pre-processing validation (fail-fast)...")
            validation_result = self._validate_request_parameters(state)
            if not validation_result["is_valid"]:
                self.log(f"  ❌ Validation failed: {validation_result['reason']}")
                return {
                    "optimization_metadata": OptimizationMetadata(
                        sample_size=0,
                        total_rows_estimate=0,
                        bytes_to_scan=0,
                        date_range=(state.request.start_date, state.request.end_date),
                        cardinality_stats={},
                        chunks=[],
                        optimization_strategy="validation_failed",
                        should_proceed=False,
                        fail_reason=validation_result['reason'],
                    ),
                    "current_agent": self.name,
                    "errors": [validation_result['reason']],
                }

            self.log("  ✓ All parameter validations passed")

            # Fetch driver set configuration from app database
            driver_set_result = await self.db.execute(
                select(DriverSet).where(
                    DriverSet.name == state.request.driver_set_name
                )
            )
            driver_set = driver_set_result.scalar_one_or_none()

            if not driver_set or driver_set.type != "bigquery":
                return {
                    "errors": [
                        f"Query optimizer requires BigQuery driver set"
                    ],
                    "current_agent": self.name,
                }

            self.log(f"  Driver Set: {driver_set.name}")
            self.log(f"  Project: {driver_set.database_name}")
            self.log(f"  Dataset: {driver_set.schema_name}")

            # Initialize BigQuery client
            bq_client = BigQueryClientManager(
                project_id=driver_set.project_id,
                dataset=driver_set.dataset,
                credentials_path=driver_set.credentials_path,
            )
            self.client = bq_client.client
            self.project_id = driver_set.project_id
            self.dataset_id = driver_set.dataset

            # Step 1: Sample data
            self.log("")
            self.log(f"→ Phase 2: Sampling data ({settings.bigquery_sample_size:,} rows)...")
            sample_data = await self._sample_data(state)
            self.log(f"  ✓ Sample retrieved: {len(sample_data):,} rows")

            # Step 2: Estimate total rows and bytes
            self.log("")
            self.log("→ Phase 3: Estimating dataset size (dry-run)...")
            total_rows, bytes_to_scan = await self._estimate_dataset_size(state)
            bytes_gb = bytes_to_scan / (1024 ** 3)
            bytes_tb = bytes_to_scan / (1024 ** 4)
            cost_estimate = bytes_to_scan / (1024 ** 4) * 5.0  # $5 per TB

            self.log(f"  Total Rows: {total_rows:,}")
            if bytes_tb >= 1:
                self.log(f"  Bytes to Scan: {bytes_tb:.2f} TB")
            else:
                self.log(f"  Bytes to Scan: {bytes_gb:.2f} GB")
            self.log(f"  Estimated Cost: ${cost_estimate:.4f}")

            # Step 3: Check dataset size thresholds (bytes and row count)
            self.log("")
            self.log("→ Phase 4: Validating against thresholds...")
            should_proceed, fail_reason = self._check_thresholds(
                total_rows, bytes_to_scan
            )

            if not should_proceed:
                self.log(f"  ❌ FAIL-FAST: {fail_reason}")
                self.log("")
                self.log("=" * 60)
                self.log("FAILED: Query Optimization (Threshold Exceeded)")
                self.log("=" * 60)
                return {
                    "optimization_metadata": OptimizationMetadata(
                        sample_size=len(sample_data),
                        total_rows_estimate=total_rows,
                        bytes_to_scan=bytes_to_scan,
                        date_range=(state.request.start_date, state.request.end_date),
                        cardinality_stats={},
                        chunks=[],
                        optimization_strategy="fail_fast",
                        should_proceed=False,
                        fail_reason=fail_reason,
                    ),
                    "current_agent": self.name,
                    "errors": [fail_reason],
                }

            self.log(f"  ✓ All thresholds passed")
            threshold_gb = settings.bigquery_max_bytes_scanned / (1024 ** 3)
            self.log(f"  Max Bytes Threshold: {threshold_gb:,.0f} GB")
            self.log(f"  Min Rows Threshold: {settings.validation_min_row_threshold:,}")

            # Step 4.5: Find actual date range with data
            self.log("")
            self.log("→ Phase 5: Finding actual date range with data...")
            actual_date_range = await self._find_actual_date_range(
                state, driver_set, bq_client
            )

            if actual_date_range:
                actual_start, actual_end = actual_date_range
                requested_days = (state.request.end_date - state.request.start_date).days
                actual_days = (actual_end - actual_start).days

                self.log(f"  Requested Range: {state.request.start_date.date()} to {state.request.end_date.date()} ({requested_days} days)")
                self.log(f"  Actual Data Range: {actual_start.date()} to {actual_end.date()} ({actual_days} days)")

                if actual_days < requested_days:
                    savings_pct = ((requested_days - actual_days) / requested_days) * 100
                    self.log(f"  ✓ Optimization: {savings_pct:.1f}% reduction in date range ({requested_days - actual_days} days saved)")
                else:
                    self.log(f"  ✓ Data covers entire requested range")
            else:
                # No data found in date range - use requested range as fallback
                actual_date_range = (state.request.start_date, state.request.end_date)
                self.log(f"  ⚠️  No data found - using requested date range")

            # Step 5: Profile data to get cardinality stats
            self.log("")
            self.log("→ Phase 6: Profiling data cardinality...")
            cardinality_stats = await self._profile_cardinality(sample_data)
            self.log(f"  Unique Customers: {cardinality_stats.get('unique_customers', 0):,}")
            self.log(f"  Unique Merchants: {cardinality_stats.get('unique_merchants', 0):,}")
            self.log(f"  Unique Products: {cardinality_stats.get('unique_products', 0):,}")

            # Step 6: Calculate optimal chunks using actual date range
            self.log("")
            self.log("→ Phase 7: Planning chunk strategy...")
            chunks, strategy = await self._calculate_chunks(
                state, total_rows, sample_data, actual_date_range
            )

            self.log(f"  Strategy: {strategy}")
            self.log(f"  Total Chunks: {len(chunks)}")
            if chunks:
                total_estimated_rows = sum(c.estimated_rows for c in chunks)
                avg_rows_per_chunk = total_estimated_rows / len(chunks) if chunks else 0
                self.log(f"  Avg Rows/Chunk: {avg_rows_per_chunk:,.0f}")
                date_span_days = (chunks[-1].end_date - chunks[0].start_date).days
                self.log(f"  Date Coverage: {date_span_days} days")

            # Step 6: Create optimization metadata
            optimization_metadata = OptimizationMetadata(
                sample_size=len(sample_data),
                total_rows_estimate=total_rows,
                bytes_to_scan=bytes_to_scan,
                date_range=(state.request.start_date, state.request.end_date),
                cardinality_stats=cardinality_stats,
                chunks=chunks,
                optimization_strategy=strategy,
                should_proceed=True,
                fail_reason=None,
            )

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Query Optimization")
            self.log(f"  Strategy: {strategy}")
            self.log(f"  Total Rows: {total_rows:,}")
            self.log(f"  Total Chunks: {len(chunks)}")
            if bytes_tb >= 1:
                self.log(f"  Data Size: {bytes_tb:.2f} TB")
            else:
                self.log(f"  Data Size: {bytes_gb:.2f} GB")
            self.log(f"  Est. Cost: ${cost_estimate:.4f}")
            self.log("=" * 60)

            return {
                "optimization_metadata": optimization_metadata,
                "current_agent": self.name,
            }

        except Exception as e:
            error_msg = f"Query optimization failed: {str(e)}"
            self.log(f"❌ {error_msg}")
            return {
                "current_agent": self.name,
                "errors": [error_msg],
            }

    async def _sample_data(self, state: WorkflowState) -> list[dict[str, Any]]:
        """
        Sample data using TABLESAMPLE for initial profiling.

        Args:
            state: Workflow state with request parameters

        Returns:
            List of sample rows as dicts
        """
        sample_size = settings.bigquery_sample_size

        query = f"""
        SELECT
            t.transaction_date,
            t.customer_id,
            t.merchant_id,
            t.product_id,
            t.amount
        FROM `{self.project_id}.{self.dataset_id}.transactions` AS t
        JOIN `{self.project_id}.{self.dataset_id}.markets` AS m
            ON t.market_id = m.id
        WHERE m.code = @market
            AND t.transaction_date >= @start_date
            AND t.transaction_date <= @end_date
        LIMIT {sample_size}
        """

        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("market", "STRING", state.request.market),
                bigquery.ScalarQueryParameter("start_date", "TIMESTAMP", state.request.start_date),
                bigquery.ScalarQueryParameter("end_date", "TIMESTAMP", state.request.end_date),
            ]
        )

        query_job = self.client.query(query, job_config=job_config)
        results = list(query_job.result())

        return [dict(row) for row in results]

    async def _estimate_dataset_size(
        self, state: WorkflowState
    ) -> tuple[int, int]:
        """
        Estimate total rows and bytes to scan using COUNT and dry-run.

        Args:
            state: Workflow state

        Returns:
            Tuple of (total_rows, bytes_to_scan)
        """
        # Query to count total rows
        count_query = f"""
        SELECT COUNT(*) as total_rows
        FROM `{self.project_id}.{self.dataset_id}.transactions` AS t
        JOIN `{self.project_id}.{self.dataset_id}.markets` AS m
            ON t.market_id = m.id
        WHERE m.code = @market
            AND t.transaction_date >= @start_date
            AND t.transaction_date <= @end_date
        """

        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("market", "STRING", state.request.market),
                bigquery.ScalarQueryParameter("start_date", "TIMESTAMP", state.request.start_date),
                bigquery.ScalarQueryParameter("end_date", "TIMESTAMP", state.request.end_date),
            ]
        )

        # Execute count query
        query_job = self.client.query(count_query, job_config=job_config)
        results = list(query_job.result())
        total_rows = results[0]["total_rows"]

        # Dry-run to estimate bytes scanned
        job_config_dry_run = bigquery.QueryJobConfig(
            query_parameters=job_config.query_parameters,
            dry_run=True,
        )

        dry_run_job = self.client.query(count_query, job_config=job_config_dry_run)
        bytes_to_scan = dry_run_job.total_bytes_processed

        return total_rows, bytes_to_scan

    async def _find_actual_date_range(
        self,
        state: WorkflowState,
        driver_set: DriverSet,
        bq_client: BigQueryClientManager,
    ) -> tuple[datetime, datetime] | None:
        """
        Find the actual date range with data for the given market.

        This optimizes chunk creation by only creating chunks for date ranges
        that actually contain data, avoiding empty queries.

        Args:
            state: Workflow state with request parameters
            driver_set: Driver set configuration
            bq_client: BigQuery client manager

        Returns:
            Tuple of (min_date, max_date) or None if no data found
        """
        query = f"""
            SELECT
                MIN(t.transaction_date) as min_date,
                MAX(t.transaction_date) as max_date
            FROM `{driver_set.database_name}.{driver_set.schema_name}.transactions` t
            JOIN `{driver_set.database_name}.{driver_set.schema_name}.markets` m
                ON t.market_id = m.id
            WHERE
                m.code = @market
                AND t.transaction_date >= @start_date
                AND t.transaction_date <= @end_date
        """

        params = {
            "market": state.request.market,
            "start_date": state.request.start_date,
            "end_date": state.request.end_date,
        }

        try:
            results = bq_client.execute_query(query, params, use_cache=True)
            if results and results[0]["min_date"] and results[0]["max_date"]:
                return (results[0]["min_date"], results[0]["max_date"])
            return None
        except Exception as e:
            self.log(f"  ⚠️  Warning: Could not determine actual date range: {e}")
            return None

    def _check_thresholds(
        self, total_rows: int, bytes_to_scan: int
    ) -> tuple[bool, str | None]:
        """
        Check if dataset exceeds configured thresholds.

        Args:
            total_rows: Estimated total rows
            bytes_to_scan: Estimated bytes to scan

        Returns:
            Tuple of (should_proceed, fail_reason)
        """
        # Check bytes threshold
        if bytes_to_scan > settings.bigquery_max_bytes_scanned:
            fail_reason = (
                f"Dataset too large: {bytes_to_scan:,} bytes exceeds "
                f"threshold of {settings.bigquery_max_bytes_scanned:,} bytes. "
                f"Please narrow your date range or add additional filters."
            )
            return False, fail_reason

        # Check if dataset is empty
        if total_rows == 0:
            fail_reason = "No data found for the specified market and date range."
            return False, fail_reason

        # Check minimum row threshold
        if total_rows < settings.validation_min_row_threshold:
            fail_reason = (
                f"Insufficient data volume: {total_rows:,} rows is below "
                f"minimum threshold of {settings.validation_min_row_threshold:,} rows. "
                f"Please expand your date range or check data availability."
            )
            return False, fail_reason

        return True, None

    async def _profile_cardinality(
        self, sample_data: list[dict[str, Any]]
    ) -> dict[str, int]:
        """
        Calculate cardinality statistics from sample data.

        Args:
            sample_data: Sample rows

        Returns:
            Dictionary of cardinality stats
        """
        if not sample_data:
            return {}

        unique_customers = len(set(row["customer_id"] for row in sample_data))
        unique_merchants = len(set(row["merchant_id"] for row in sample_data))
        unique_products = len(set(row["product_id"] for row in sample_data))

        return {
            "unique_customers": unique_customers,
            "unique_merchants": unique_merchants,
            "unique_products": unique_products,
        }

    async def _calculate_chunks(
        self,
        state: WorkflowState,
        total_rows: int,
        sample_data: list[dict[str, Any]],
        actual_date_range: tuple[datetime, datetime] | None = None,
    ) -> tuple[list[ChunkMetadata], str]:
        """
        Calculate optimal chunks based on row count distribution.

        Uses dynamic chunking strategy: analyzes date distribution in sample,
        then creates chunks that aim for ~100K rows each.

        Args:
            state: Workflow state
            total_rows: Estimated total rows
            sample_data: Sample data for distribution analysis
            actual_date_range: Optional tuple of (min_date, max_date) with actual data

        Returns:
            Tuple of (list of chunks, strategy name)
        """
        # Use actual date range if provided, otherwise fall back to requested range
        start_date = actual_date_range[0] if actual_date_range else state.request.start_date
        end_date = actual_date_range[1] if actual_date_range else state.request.end_date

        target_rows_per_chunk = settings.bigquery_target_rows_per_chunk

        # Strategy 1: Single query if dataset is small
        if total_rows <= target_rows_per_chunk:
            chunks = [self._create_chunk(
                chunk_id="chunk_0",
                start_date=start_date,
                end_date=end_date,
                estimated_rows=total_rows,
            )]
            return chunks, "single_query"

        # Strategy 2: Dynamic chunking based on date distribution
        # Analyze date distribution in sample
        if sample_data:
            date_range = (end_date - start_date).days
            num_chunks = max(1, int(total_rows / target_rows_per_chunk))

            # Limit to reasonable maximum (prevent extreme cases)
            # Note: Chunks are processed in batches of max_parallel_queries (default: 10)
            # via semaphore queueing, so we can create many chunks without overloading
            num_chunks = min(num_chunks, settings.bigquery_max_chunks)

            # Calculate days per chunk
            days_per_chunk = max(1, date_range // num_chunks)

            chunks = []
            current_date = start_date
            chunk_idx = 0

            # Continue until entire date range is covered
            while current_date < end_date:
                chunk_start = current_date
                chunk_end = min(
                    current_date + timedelta(days=days_per_chunk),
                    end_date
                )

                # Estimate rows for this chunk (proportional to days)
                chunk_days = (chunk_end - chunk_start).days
                estimated_chunk_rows = int(
                    total_rows * (chunk_days / date_range)
                )

                chunks.append(self._create_chunk(
                    chunk_id=f"chunk_{chunk_idx}",
                    start_date=chunk_start,
                    end_date=chunk_end,
                    estimated_rows=estimated_chunk_rows,
                ))

                current_date = chunk_end
                chunk_idx += 1

                # Safety check: prevent infinite loops
                if chunk_idx > settings.bigquery_max_chunks:
                    break

            return chunks, "dynamic_chunks"

        # Fallback: Monthly chunks
        return await self._create_monthly_chunks(state, total_rows, actual_date_range), "monthly_chunks"

    async def _create_monthly_chunks(
        self, state: WorkflowState, total_rows: int, actual_date_range: tuple[datetime, datetime] | None = None
    ) -> list[ChunkMetadata]:
        """
        Create chunks by month (fallback strategy).

        Args:
            state: Workflow state
            total_rows: Estimated total rows
            actual_date_range: Optional tuple of (min_date, max_date) with actual data

        Returns:
            List of monthly chunks
        """
        # Use actual date range if provided, otherwise fall back to requested range
        start_date = actual_date_range[0] if actual_date_range else state.request.start_date
        end_date = actual_date_range[1] if actual_date_range else state.request.end_date

        chunks = []
        current_date = start_date

        chunk_idx = 0
        while current_date < end_date:
            chunk_start = current_date
            chunk_end = min(
                current_date + relativedelta(months=1),
                end_date
            )

            # Estimate rows proportionally
            total_days = (end_date - start_date).days
            chunk_days = (chunk_end - chunk_start).days
            estimated_rows = int(total_rows * (chunk_days / total_days))

            chunks.append(self._create_chunk(
                chunk_id=f"chunk_{chunk_idx}",
                start_date=chunk_start,
                end_date=chunk_end,
                estimated_rows=estimated_rows,
            ))

            current_date = chunk_end
            chunk_idx += 1

        return chunks

    def _create_chunk(
        self,
        chunk_id: str,
        start_date: datetime,
        end_date: datetime,
        estimated_rows: int,
    ) -> ChunkMetadata:
        """
        Create a chunk metadata object with query template.

        Includes per-chunk validation aggregates if enabled (Phase 2).

        Args:
            chunk_id: Unique chunk identifier
            start_date: Chunk start date
            end_date: Chunk end date
            estimated_rows: Estimated rows in chunk

        Returns:
            ChunkMetadata object
        """
        if settings.validation_enable_per_chunk:
            # PHASE 2: Enhanced query with validation aggregates
            query_template = f"""
            WITH base_data AS (
                SELECT
                    t.id, t.transaction_code, t.amount, t.quantity,
                    t.transaction_date, t.payment_method, t.status,
                    t.risk_score, t.is_fraudulent,
                    t.customer_id, t.merchant_id, t.product_id, t.market_id,
                    m.code as market_code
                FROM `{self.project_id}.{self.dataset_id}.transactions` AS t
                JOIN `{self.project_id}.{self.dataset_id}.markets` AS m
                    ON t.market_id = m.id
                WHERE m.code = @market
                    AND t.transaction_date >= @chunk_start
                    AND t.transaction_date < @chunk_end
            ),
            validation_metrics AS (
                SELECT
                    -- Validation aggregates (computed once per chunk)
                    COUNT(*) as _val_total_rows,
                    COUNT(DISTINCT id) as _val_unique_ids,
                    COUNTIF(amount IS NULL) as _val_null_amount,
                    COUNTIF(transaction_date IS NULL) as _val_null_date,
                    COUNTIF(customer_id IS NULL) as _val_null_customer,
                    COUNTIF(amount < 0) as _val_negative_amount,
                    COUNTIF(transaction_date > CURRENT_TIMESTAMP()) as _val_future_date,
                    COUNT(DISTINCT amount) as _val_unique_amounts,
                    COUNT(DISTINCT payment_method) as _val_unique_payment_methods,
                    IFNULL(STDDEV(amount), 0) as _val_amount_variance
                FROM base_data
            )
            SELECT
                base_data.*,
                validation_metrics.* EXCEPT(_val_total_rows)  -- Exclude to avoid conflicts
            FROM base_data
            CROSS JOIN validation_metrics
            ORDER BY base_data.transaction_date
            """
        else:
            # Simple query without validation (backward compatible)
            query_template = f"""
            SELECT
                t.id, t.transaction_code, t.amount, t.quantity,
                t.transaction_date, t.payment_method, t.status,
                t.risk_score, t.is_fraudulent,
                t.customer_id, t.merchant_id, t.product_id, t.market_id,
                m.code as market_code
            FROM `{self.project_id}.{self.dataset_id}.transactions` AS t
            JOIN `{self.project_id}.{self.dataset_id}.markets` AS m
                ON t.market_id = m.id
            WHERE m.code = @market
                AND t.transaction_date >= @chunk_start
                AND t.transaction_date < @chunk_end
            ORDER BY t.transaction_date
            """

        return ChunkMetadata(
            chunk_id=chunk_id,
            start_date=start_date,
            end_date=end_date,
            estimated_rows=estimated_rows,
            query_template=query_template,
            status="pending",
        )

    def _validate_request_parameters(self, state: WorkflowState) -> dict[str, Any]:
        """
        Validate request parameters before executing any queries.

        PHASE 1: Pre-processing validation checks (fail-fast, zero cost).

        Args:
            state: Workflow state with request parameters

        Returns:
            Dictionary with is_valid (bool) and reason (str) if invalid
        """
        request = state.request

        # Check 1: Date range reasonableness (prevent excessive queries)
        date_range_days = (request.end_date - request.start_date).days
        if date_range_days > settings.validation_max_date_range_days:
            return {
                "is_valid": False,
                "reason": (
                    f"Date range too large: {date_range_days} days exceeds "
                    f"maximum of {settings.validation_max_date_range_days} days. "
                    f"Please narrow your date range to reduce query cost."
                )
            }

        # Check 2: Date range validity (end > start)
        if request.end_date <= request.start_date:
            return {
                "is_valid": False,
                "reason": "Invalid date range: end_date must be after start_date."
            }

        # Check 3: Future date validation (if disabled)
        if not settings.validation_allow_future_dates:
            now = datetime.utcnow()
            if request.end_date > now:
                return {
                    "is_valid": False,
                    "reason": (
                        f"Future dates not allowed: end_date ({request.end_date.isoformat()}) "
                        f"is after current time ({now.isoformat()}). "
                        f"Please use historical data only."
                    )
                }
            if request.start_date > now:
                return {
                    "is_valid": False,
                    "reason": (
                        f"Future dates not allowed: start_date ({request.start_date.isoformat()}) "
                        f"is after current time ({now.isoformat()}). "
                        f"Please use historical data only."
                    )
                }

        # Check 4: Market code format (basic validation)
        if not request.market or len(request.market) < 2 or len(request.market) > 10:
            return {
                "is_valid": False,
                "reason": f"Invalid market code: '{request.market}' must be 2-10 characters."
            }

        # Check 5: Max features reasonableness
        if request.max_features < 1 or request.max_features > 100:
            return {
                "is_valid": False,
                "reason": f"Invalid max_features: {request.max_features} must be between 1 and 100."
            }

        # All validations passed
        return {
            "is_valid": True,
            "reason": None
        }
