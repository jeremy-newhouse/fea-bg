"""
BigQuery client manager with caching and connection handling.

Provides a managed BigQuery client with query result caching,
partition filtering, and authentication handling.
"""

import hashlib
import json
import logging
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

from google.cloud import bigquery
from google.oauth2 import service_account

from app.core.config import settings

logger = logging.getLogger(__name__)


class BigQueryClientManager:
    """
    Manages BigQuery client connections with caching and optimization.

    Features:
    - Service account or application default credentials authentication
    - Query result caching with configurable TTL
    - Partition-aware query building
    - Connection pooling via BigQuery client
    """

    def __init__(
        self,
        project_id: str | None = None,
        dataset: str | None = None,
        credentials_path: str | None = None,
        cache_ttl: int | None = None,
    ):
        """
        Initialize BigQuery client manager.

        Args:
            project_id: GCP project ID (required for data source, defaults to feature store settings for feature store)
            dataset: BigQuery dataset name (required for data source, defaults to feature store settings for feature store)
            credentials_path: Path to service account JSON (optional, uses application default credentials if not provided)
            cache_ttl: Query cache TTL in seconds (defaults to settings.bigquery_query_cache_ttl)
        """
        self.project_id = project_id
        self.dataset = dataset
        self.credentials_path = credentials_path
        self.cache_ttl = cache_ttl or settings.bigquery_query_cache_ttl

        # Initialize client
        self._client: bigquery.Client | None = None
        self._query_cache: dict[str, tuple[Any, datetime]] = {}

        logger.info(
            f"BigQueryClientManager initialized for project={self.project_id}, dataset={self.dataset}"
        )

    @property
    def client(self) -> bigquery.Client:
        """
        Get or create BigQuery client with proper authentication.

        Returns:
            Authenticated BigQuery client
        """
        if self._client is None:
            if self.credentials_path:
                # Use service account credentials
                logger.info(
                    f"Authenticating with service account: {self.credentials_path}"
                )
                credentials = service_account.Credentials.from_service_account_file(
                    self.credentials_path,
                    scopes=["https://www.googleapis.com/auth/bigquery"],
                )
                self._client = bigquery.Client(
                    project=self.project_id, credentials=credentials
                )
            else:
                # Use application default credentials
                logger.info("Authenticating with application default credentials")
                self._client = bigquery.Client(project=self.project_id)

        return self._client

    def _get_cache_key(self, query: str, params: dict[str, Any] | None = None) -> str:
        """
        Generate cache key for query and parameters.

        Args:
            query: SQL query string
            params: Query parameters

        Returns:
            MD5 hash of query + params
        """
        cache_data = {"query": query, "params": params or {}}
        cache_str = json.dumps(cache_data, sort_keys=True, default=str)
        return hashlib.md5(cache_str.encode()).hexdigest()

    def _get_cached_result(
        self, cache_key: str
    ) -> tuple[Any, datetime] | None:
        """
        Retrieve cached query result if not expired.

        Args:
            cache_key: Cache key

        Returns:
            Cached result and timestamp, or None if expired/missing
        """
        if cache_key in self._query_cache:
            result, cached_at = self._query_cache[cache_key]
            age_seconds = (datetime.utcnow() - cached_at).total_seconds()

            if age_seconds < self.cache_ttl:
                logger.debug(
                    f"Cache hit for key={cache_key[:8]}... (age={age_seconds:.1f}s)"
                )
                return result, cached_at
            else:
                logger.debug(f"Cache expired for key={cache_key[:8]}...")
                del self._query_cache[cache_key]

        return None

    def _set_cached_result(self, cache_key: str, result: Any) -> None:
        """
        Store query result in cache.

        Args:
            cache_key: Cache key
            result: Query result to cache
        """
        self._query_cache[cache_key] = (result, datetime.utcnow())
        logger.debug(f"Cached result for key={cache_key[:8]}...")

    def execute_query(
        self,
        query: str,
        params: dict[str, Any] | None = None,
        use_cache: bool = True,
    ) -> list[dict[str, Any]]:
        """
        Execute BigQuery SQL query with optional caching.

        Args:
            query: SQL query string
            params: Query parameters for parameterized queries
            use_cache: Whether to use query result caching

        Returns:
            List of result rows as dictionaries
        """
        # Check cache if enabled
        cache_key = self._get_cache_key(query, params) if use_cache else None
        if use_cache and cache_key:
            cached = self._get_cached_result(cache_key)
            if cached:
                result, _ = cached
                return result

        # Execute query
        logger.info(f"Executing BigQuery query (params={list(params.keys()) if params else 'none'})")
        logger.debug(f"Query: {query[:200]}...")

        job_config = bigquery.QueryJobConfig()
        if params:
            # Convert params to BigQuery ScalarQueryParameter format
            job_config.query_parameters = [
                bigquery.ScalarQueryParameter(key, self._infer_param_type(val), val)
                for key, val in params.items()
            ]

        query_job = self.client.query(query, job_config=job_config)
        results = query_job.result()

        # Convert to list of dictionaries
        rows = [dict(row) for row in results]
        logger.info(f"Query returned {len(rows)} rows")

        # Cache results if enabled
        if use_cache and cache_key:
            self._set_cached_result(cache_key, rows)

        return rows

    def _infer_param_type(self, value: Any) -> str:
        """
        Infer BigQuery parameter type from Python value.

        Args:
            value: Python value

        Returns:
            BigQuery type string
        """
        if isinstance(value, bool):
            return "BOOL"
        elif isinstance(value, int):
            return "INT64"
        elif isinstance(value, float):
            return "FLOAT64"
        elif isinstance(value, str):
            return "STRING"
        elif isinstance(value, datetime):
            return "TIMESTAMP"
        else:
            return "STRING"

    def build_partition_filter(
        self,
        partition_column: str,
        start_date: datetime,
        end_date: datetime,
    ) -> str:
        """
        Build partition filter for date-based partitioning.

        Args:
            partition_column: Name of partition column
            start_date: Start date (inclusive)
            end_date: End date (inclusive)

        Returns:
            SQL WHERE clause fragment
        """
        return (
            f"{partition_column} >= @start_date AND {partition_column} <= @end_date"
        )

    def create_table(
        self,
        table_name: str,
        schema: list[bigquery.SchemaField],
        exists_ok: bool = True,
    ) -> bigquery.Table:
        """
        Create BigQuery table with given schema.

        Args:
            table_name: Table name (without dataset prefix)
            schema: List of BigQuery SchemaField objects
            exists_ok: If True, ignore AlreadyExists errors

        Returns:
            Created/existing table object
        """
        table_id = f"{self.project_id}.{self.dataset}.{table_name}"
        table = bigquery.Table(table_id, schema=schema)

        table = self.client.create_table(table, exists_ok=exists_ok)
        logger.info(f"{'Created' if not exists_ok else 'Ensured'} table: {table_id}")

        return table

    def insert_rows_batch(
        self,
        table_name: str,
        rows: list[dict[str, Any]],
        batch_size: int = 1000,
    ) -> int:
        """
        Insert rows in batches using load jobs (free tier compatible).

        Args:
            table_name: Table name (without dataset prefix)
            rows: List of row dictionaries
            batch_size: Number of rows per batch

        Returns:
            Total number of rows inserted
        """
        table_id = f"{self.project_id}.{self.dataset}.{table_name}"
        total_inserted = 0

        # Insert in batches
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]

            job_config = bigquery.LoadJobConfig(
                write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
                source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
            )

            load_job = self.client.load_table_from_json(
                batch, table_id, job_config=job_config
            )
            load_job.result()  # Wait for job to complete

            total_inserted += len(batch)
            logger.info(
                f"Inserted batch {i // batch_size + 1}: {len(batch)} rows ({total_inserted}/{len(rows)} total)"
            )

        return total_inserted

    def get_table_schema(self, table_name: str) -> list[bigquery.SchemaField]:
        """
        Get schema for existing table.

        Args:
            table_name: Table name (without dataset prefix)

        Returns:
            List of SchemaField objects
        """
        table_id = f"{self.project_id}.{self.dataset}.{table_name}"
        table = self.client.get_table(table_id)
        return table.schema

    def create_dataset_if_not_exists(self, dataset_id: str | None = None) -> None:
        """
        Create BigQuery dataset if it doesn't exist.

        Args:
            dataset_id: Dataset ID (defaults to self.dataset)
        """
        dataset_id = dataset_id or self.dataset
        full_dataset_id = f"{self.project_id}.{dataset_id}"

        dataset = bigquery.Dataset(full_dataset_id)
        dataset.location = "US"  # Default to US location

        try:
            self.client.create_dataset(dataset, exists_ok=True)
            logger.info(f"Ensured dataset exists: {full_dataset_id}")
        except Exception as e:
            logger.error(f"Failed to create dataset {full_dataset_id}: {e}")
            raise

    def close(self) -> None:
        """Close BigQuery client connection."""
        if self._client:
            self._client.close()
            self._client = None
            logger.info("BigQuery client closed")


@lru_cache(maxsize=10)
def get_bigquery_client(
    project_id: str | None = None,
    dataset: str | None = None,
    credentials_path: str | None = None,
) -> BigQueryClientManager:
    """
    Get or create cached BigQuery client manager.

    Args:
        project_id: GCP project ID
        dataset: BigQuery dataset name
        credentials_path: Path to service account JSON

    Returns:
        BigQueryClientManager instance
    """
    return BigQueryClientManager(
        project_id=project_id,
        dataset=dataset,
        credentials_path=credentials_path,
    )
