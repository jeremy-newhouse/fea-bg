"""
Parallel execution utilities for BigQuery queries.

Provides functions to execute multiple BigQuery queries in parallel
while respecting rate limits and handling errors gracefully.
"""

import asyncio
from typing import Any, Callable
from datetime import datetime

from google.cloud import bigquery
from google.api_core import exceptions as google_exceptions

from app.core.config import settings
from app.schemas.feature_engineering import ChunkMetadata, ChunkValidationResult


class ParallelExecutor:
    """
    Executes BigQuery queries in parallel with rate limiting and error handling.
    """

    def __init__(
        self,
        client: bigquery.Client,
        max_concurrency: int | None = None,
        agent_name: str = "ParallelExecutor"
    ):
        """
        Initialize the parallel executor.

        Args:
            client: BigQuery client instance
            max_concurrency: Maximum number of concurrent queries (default from settings)
            agent_name: Name of the calling agent (for logging)
        """
        self.client = client
        self.max_concurrency = max_concurrency or settings.bigquery_max_parallel_queries
        self.semaphore = asyncio.Semaphore(self.max_concurrency)
        self.agent_name = agent_name
        self.completed_chunks = 0
        self.total_chunks = 0

    async def execute_query_async(
        self,
        query: str,
        query_params: list[bigquery.ScalarQueryParameter] | None = None,
        chunk_metadata: ChunkMetadata | None = None,
    ) -> tuple[list[dict[str, Any]], ChunkMetadata | None]:
        """
        Execute a single BigQuery query asynchronously.

        Args:
            query: SQL query string
            query_params: Optional list of query parameters
            chunk_metadata: Optional chunk metadata to track execution

        Returns:
            Tuple of (results as list of dicts, updated chunk_metadata)

        Raises:
            Exception: If query execution fails
        """
        async with self.semaphore:
            # Run query in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            try:
                if chunk_metadata:
                    chunk_metadata.status = "processing"

                # Configure query job
                job_config = bigquery.QueryJobConfig(
                    query_parameters=query_params or [],
                    use_query_cache=True,
                )

                # Execute query (blocking call, run in executor)
                query_job = await loop.run_in_executor(
                    None,
                    lambda: self.client.query(query, job_config=job_config)
                )

                # Wait for results (blocking call, run in executor)
                results = await loop.run_in_executor(
                    None,
                    lambda: list(query_job.result())
                )

                # Convert rows to dicts
                results_dicts = [dict(row) for row in results]

                # PHASE 2: Extract and validate chunk (if enabled)
                if chunk_metadata and settings.validation_enable_per_chunk:
                    cleaned_results, validation_result = self._extract_and_validate_chunk(
                        results_dicts, chunk_metadata
                    )
                    chunk_metadata.validation_result = validation_result
                    chunk_metadata.actual_rows = len(cleaned_results)

                    # Mark as failed if validation didn't pass
                    if validation_result and not validation_result.validation_passed:
                        chunk_metadata.status = "failed"
                        chunk_metadata.error = f"Validation failed: {'; '.join(validation_result.validation_errors)}"
                        raise Exception(chunk_metadata.error)
                    else:
                        chunk_metadata.status = "completed"

                    return cleaned_results, chunk_metadata
                else:
                    # No validation, return as-is
                    if chunk_metadata:
                        chunk_metadata.status = "completed"
                        chunk_metadata.actual_rows = len(results_dicts)

                    return results_dicts, chunk_metadata

            except google_exceptions.GoogleAPIError as e:
                error_msg = f"BigQuery API error: {str(e)}"
                if chunk_metadata:
                    chunk_metadata.status = "failed"
                    chunk_metadata.error = error_msg
                raise Exception(error_msg) from e

            except Exception as e:
                error_msg = f"Query execution error: {str(e)}"
                if chunk_metadata:
                    chunk_metadata.status = "failed"
                    chunk_metadata.error = error_msg
                raise Exception(error_msg) from e

    def _extract_and_validate_chunk(
        self,
        results_dicts: list[dict[str, Any]],
        chunk_metadata: ChunkMetadata
    ) -> tuple[list[dict[str, Any]], ChunkValidationResult | None]:
        """
        Extract validation metrics from chunk results and validate.

        PHASE 2: Per-chunk validation processing.

        Args:
            results_dicts: Query results as list of dicts
            chunk_metadata: Chunk metadata

        Returns:
            Tuple of (cleaned_results, validation_result)
            - cleaned_results: Results with validation columns removed
            - validation_result: ChunkValidationResult if validation enabled, else None
        """
        if not settings.validation_enable_per_chunk or not results_dicts:
            return results_dicts, None

        # Extract validation metrics from first row (same for all rows due to CROSS JOIN)
        first_row = results_dicts[0]

        # Check if validation columns exist
        if "_val_unique_ids" not in first_row:
            return results_dicts, None

        # Extract validation metrics
        val_unique_ids = first_row.get("_val_unique_ids", 0)
        val_null_amount = first_row.get("_val_null_amount", 0)
        val_null_date = first_row.get("_val_null_date", 0)
        val_null_customer = first_row.get("_val_null_customer", 0)
        val_negative_amount = first_row.get("_val_negative_amount", 0)
        val_future_date = first_row.get("_val_future_date", 0)
        val_unique_amounts = first_row.get("_val_unique_amounts", 0)
        val_unique_payment_methods = first_row.get("_val_unique_payment_methods", 0)
        val_amount_variance = first_row.get("_val_amount_variance", 0.0)

        total_rows = len(results_dicts)

        # Build validation result
        null_counts = {
            "amount": val_null_amount,
            "transaction_date": val_null_date,
            "customer_id": val_null_customer,
        }
        null_percentages = {
            k: (v / total_rows) if total_rows > 0 else 0.0
            for k, v in null_counts.items()
        }
        unique_value_counts = {
            "amount": val_unique_amounts,
            "payment_method": val_unique_payment_methods,
        }
        variance_stats = {
            "amount": val_amount_variance
        }

        # Validate against thresholds
        validation_errors = []
        validation_warnings = []

        # Check 1: Duplicate keys
        duplicate_percentage = (total_rows - val_unique_ids) / total_rows if total_rows > 0 else 0.0
        if duplicate_percentage > settings.validation_max_duplicate_percentage:
            validation_errors.append(
                f"Duplicate keys: {duplicate_percentage:.1%} exceeds threshold of {settings.validation_max_duplicate_percentage:.1%}"
            )

        # Check 2: NULL percentages
        for col, pct in null_percentages.items():
            if pct > settings.validation_max_null_percentage:
                validation_errors.append(
                    f"High NULL rate in {col}: {pct:.1%} exceeds threshold of {settings.validation_max_null_percentage:.1%}"
                )

        # Check 3: Negative amounts (should be zero for valid data)
        if val_negative_amount > 0:
            validation_errors.append(
                f"Negative amounts detected: {val_negative_amount} rows have amount < 0"
            )

        # Check 4: Future dates (should be zero unless explicitly allowed)
        if val_future_date > 0 and not settings.validation_allow_future_dates:
            validation_errors.append(
                f"Future dates detected: {val_future_date} rows have transaction_date > now()"
            )

        # Check 5: Constant columns (low cardinality)
        for col, unique_count in unique_value_counts.items():
            if unique_count < settings.validation_constant_column_threshold:
                validation_warnings.append(
                    f"Low cardinality in {col}: only {unique_count} unique values (may be constant)"
                )

        # Check 6: Low variance
        if variance_stats["amount"] < settings.validation_min_variance_threshold:
            validation_warnings.append(
                f"Low variance in amount: {variance_stats['amount']:.4f} < {settings.validation_min_variance_threshold}"
            )

        validation_result = ChunkValidationResult(
            chunk_id=chunk_metadata.chunk_id,
            total_rows=total_rows,
            unique_ids=val_unique_ids,
            null_counts=null_counts,
            null_percentages=null_percentages,
            negative_amount_count=val_negative_amount,
            future_date_count=val_future_date,
            unique_value_counts=unique_value_counts,
            variance_stats=variance_stats,
            validation_passed=len(validation_errors) == 0,
            validation_errors=validation_errors,
            validation_warnings=validation_warnings,
        )

        # Remove validation columns from results
        validation_columns = {
            "_val_unique_ids", "_val_null_amount", "_val_null_date",
            "_val_null_customer", "_val_negative_amount", "_val_future_date",
            "_val_unique_amounts", "_val_unique_payment_methods", "_val_amount_variance"
        }
        cleaned_results = [
            {k: v for k, v in row.items() if k not in validation_columns}
            for row in results_dicts
        ]

        return cleaned_results, validation_result

    def log(self, message: str) -> None:
        """Log a message with timestamp and agent name."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] [{self.agent_name}] {message}")

    async def execute_chunks_parallel(
        self,
        chunks: list[ChunkMetadata],
        query_params_fn: Callable[[ChunkMetadata], list[bigquery.ScalarQueryParameter]] | None = None,
    ) -> tuple[list[dict[str, Any]], list[ChunkMetadata]]:
        """
        Execute multiple query chunks in parallel.

        Args:
            chunks: List of chunk metadata with query templates
            query_params_fn: Optional function to generate query parameters for each chunk

        Returns:
            Tuple of (combined results, updated chunks with execution metadata)

        Raises:
            Exception: If any chunk fails (after attempting all chunks)
        """
        self.total_chunks = len(chunks)
        self.completed_chunks = 0

        tasks = []
        for chunk in chunks:
            # Generate query parameters if function provided
            query_params = query_params_fn(chunk) if query_params_fn else None

            # Create task for this chunk (with progress callback)
            task = self._execute_chunk_with_progress(
                chunk=chunk,
                query_params=query_params,
            )
            tasks.append(task)

        # Execute all tasks in parallel (respecting semaphore limit)
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Separate successful results from failures
        combined_results: list[dict[str, Any]] = []
        updated_chunks: list[ChunkMetadata] = []
        failed_chunks: list[str] = []

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                failed_chunks.append(f"Chunk {chunks[i].chunk_id}: {str(result)}")
                # Still include the chunk (with failed status)
                updated_chunks.append(chunks[i])
            else:
                chunk_results, updated_chunk_metadata = result
                combined_results.extend(chunk_results)
                # Collect updated chunk metadata (with validation results)
                if updated_chunk_metadata:
                    updated_chunks.append(updated_chunk_metadata)
                else:
                    updated_chunks.append(chunks[i])

        # Raise exception if any chunks failed
        if failed_chunks:
            error_msg = f"Failed to execute {len(failed_chunks)} chunk(s):\n" + "\n".join(failed_chunks)
            raise Exception(error_msg)

        return combined_results, updated_chunks

    async def _execute_chunk_with_progress(
        self,
        chunk: ChunkMetadata,
        query_params: list[bigquery.ScalarQueryParameter] | None = None,
    ) -> tuple[list[dict[str, Any]], ChunkMetadata | None]:
        """
        Execute a single chunk with progress logging.

        Args:
            chunk: Chunk metadata
            query_params: Query parameters for this chunk

        Returns:
            Tuple of (results, updated chunk metadata)
        """
        result = await self.execute_query_async(
            query=chunk.query_template,
            query_params=query_params,
            chunk_metadata=chunk,
        )

        # Update progress counter
        self.completed_chunks += 1

        # Log progress (every chunk to show activity)
        chunk_results, updated_chunk = result
        row_count = len(chunk_results) if chunk_results else 0
        self.log(
            f"  Chunk {self.completed_chunks}/{self.total_chunks} complete | "
            f"{updated_chunk.chunk_id} | {row_count:,} rows | "
            f"Status: {updated_chunk.status}"
        )

        return result

    async def execute_batch_insert(
        self,
        table_id: str,
        rows: list[dict[str, Any]],
        batch_size: int | None = None,
    ) -> int:
        """
        Insert rows into BigQuery table in batches.

        Args:
            table_id: Fully qualified table ID (project.dataset.table)
            rows: List of row dicts to insert
            batch_size: Number of rows per batch (default from settings)

        Returns:
            Total number of rows inserted

        Raises:
            Exception: If any batch insert fails
        """
        batch_size = batch_size or settings.bigquery_batch_size
        total_inserted = 0

        # Split rows into batches
        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]

            try:
                # Insert batch (blocking call, run in executor)
                loop = asyncio.get_event_loop()
                errors = await loop.run_in_executor(
                    None,
                    lambda: self.client.insert_rows_json(table_id, batch)
                )

                if errors:
                    error_msg = f"Batch insert errors: {errors}"
                    raise Exception(error_msg)

                total_inserted += len(batch)

            except Exception as e:
                raise Exception(f"Failed to insert batch {i // batch_size + 1}: {str(e)}") from e

        return total_inserted

    async def execute_batch_insert_parallel(
        self,
        table_id: str,
        rows: list[dict[str, Any]],
        batch_size: int | None = None,
        max_concurrent_inserts: int | None = None,
    ) -> int:
        """
        Insert rows into BigQuery table in PARALLEL batches.

        This method significantly improves write performance by executing
        multiple batch inserts concurrently instead of sequentially.

        Args:
            table_id: Fully qualified table ID (project.dataset.table)
            rows: List of row dicts to insert
            batch_size: Number of rows per batch (default from settings)
            max_concurrent_inserts: Max concurrent insert operations (default from settings)

        Returns:
            Total number of rows inserted

        Raises:
            Exception: If any batch insert fails

        Performance:
            - 5M rows, 500 batches (10K each)
            - Sequential: ~250s (0.5s per batch)
            - Parallel (10 concurrent): ~25s (10x speedup)
        """
        batch_size = batch_size or settings.bigquery_batch_size
        max_concurrent = max_concurrent_inserts or settings.bigquery_max_concurrent_inserts

        # Split rows into batches
        batches = [rows[i:i + batch_size] for i in range(0, len(rows), batch_size)]

        if not batches:
            return 0

        total_batches = len(batches)
        completed_batches = 0

        self.log(f"  Starting parallel batch insert: {total_batches} batches, {len(rows):,} total rows")
        self.log(f"  Batch size: {batch_size:,} rows | Max concurrency: {max_concurrent}")

        # Create semaphore to limit concurrent inserts
        semaphore = asyncio.Semaphore(max_concurrent)

        async def insert_batch_with_semaphore(batch: list[dict[str, Any]], batch_num: int) -> int:
            """Insert a single batch with concurrency control."""
            nonlocal completed_batches
            async with semaphore:
                try:
                    # Execute insert in thread pool (BigQuery client is blocking)
                    loop = asyncio.get_event_loop()
                    errors = await loop.run_in_executor(
                        None,
                        lambda: self.client.insert_rows_json(table_id, batch)
                    )

                    if errors:
                        error_msg = f"Batch {batch_num} insert errors: {errors}"
                        raise Exception(error_msg)

                    completed_batches += 1
                    # Log progress every 10 batches or on last batch
                    if completed_batches % 10 == 0 or completed_batches == total_batches:
                        self.log(f"  Insert progress: {completed_batches}/{total_batches} batches complete")

                    return len(batch)

                except Exception as e:
                    raise Exception(f"Failed to insert batch {batch_num}: {str(e)}") from e

        # Execute all batches in parallel
        try:
            results = await asyncio.gather(*[
                insert_batch_with_semaphore(batch, i + 1)
                for i, batch in enumerate(batches)
            ])

            total_inserted = sum(results)
            self.log(f"✓ Batch insert complete: {total_inserted:,} rows inserted successfully")
            return total_inserted

        except Exception as e:
            # If any batch fails, propagate the error
            raise Exception(f"Parallel batch insert failed: {str(e)}") from e


def create_standard_query_params(
    market: str,
    start_date: datetime,
    end_date: datetime,
) -> list[bigquery.ScalarQueryParameter]:
    """
    Create standard query parameters for BigQuery queries.

    Args:
        market: Market code
        start_date: Query start date
        end_date: Query end date

    Returns:
        List of BigQuery query parameters
    """
    return [
        bigquery.ScalarQueryParameter("market", "STRING", market),
        bigquery.ScalarQueryParameter("start_date", "TIMESTAMP", start_date),
        bigquery.ScalarQueryParameter("end_date", "TIMESTAMP", end_date),
    ]


def chunk_params_factory(chunk: ChunkMetadata, market: str) -> list[bigquery.ScalarQueryParameter]:
    """
    Factory function to create query parameters for a specific chunk.

    Args:
        chunk: Chunk metadata with date boundaries
        market: Market code

    Returns:
        List of query parameters for this chunk
    """
    return [
        bigquery.ScalarQueryParameter("market", "STRING", market),
        bigquery.ScalarQueryParameter("chunk_start", "TIMESTAMP", chunk.start_date),
        bigquery.ScalarQueryParameter("chunk_end", "TIMESTAMP", chunk.end_date),
    ]
