"""
BigQuery Feature Materializer Agent.

Creates a dedicated BigQuery table per feature pack with actual materialized data.
"""

from datetime import datetime
from typing import Any
import re

from google.cloud import bigquery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import BaseAgent
from app.core.bigquery_client import BigQueryClientManager
from app.core.config import settings
from app.models import DriverSet
from app.schemas.feature_engineering import WorkflowState


class BigQueryFeatureMaterializerAgent(BaseAgent):
    """
    Agent that materializes actual feature data into dedicated BigQuery tables.

    Creates one BigQuery table per feature pack with columns for each feature.
    Uses batch operations for cost-effective inserts.
    """

    # Feature name to BigQuery SQL expression mapping
    BIGQUERY_FEATURE_MAPPINGS = {
        "amount": "transactions.amount",
        "transaction_amount": "transactions.amount",
        "quantity": "transactions.quantity",
        "risk_score": "transactions.risk_score",
        "payment_method": "transactions.payment_method",
        "status": "transactions.status",
        "is_fraudulent": "transactions.is_fraudulent",
        "transaction_date": "transactions.transaction_date",
        "transaction_hour": "EXTRACT(HOUR FROM transactions.transaction_date)",
        "transaction_day_of_week": "EXTRACT(DAYOFWEEK FROM transactions.transaction_date)",
        "transaction_month": "EXTRACT(MONTH FROM transactions.transaction_date)",
        "log_amount": "LOG(transactions.amount + 1)",  # BigQuery uses LOG not LN
        "amount_squared": "POWER(transactions.amount, 2)",  # POWER is same
        "risk_amount_ratio": "transactions.risk_score * transactions.amount",
        "is_high_risk": "CASE WHEN transactions.risk_score > 50 THEN 1 ELSE 0 END",
        "is_large_transaction": "CASE WHEN transactions.amount > 1000 THEN 1 ELSE 0 END",
    }

    def __init__(self, llm: Any, db: AsyncSession):
        super().__init__(llm, "BigQueryFeatureMaterializer")
        self.db = db

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Materialize feature data into a dedicated BigQuery table.
        """
        self.log("=" * 60)
        self.log(
            f"STARTING: BigQuery Feature Materializer | Market: {state.request.market} | "
            f"Features: {len(state.selected_features) if state.selected_features else 0}"
        )
        self.log("=" * 60)

        try:
            if not state.selected_features:
                return {
                    "errors": ["No selected features to materialize"],
                    "current_agent": self.name,
                }

            self.log("")
            self.log(f"→ Loading driver set configuration...")
            # Get driver set for SOURCE data
            driver_set_result = await self.db.execute(
                select(DriverSet).where(DriverSet.name == state.request.driver_set_name)
            )
            driver_set = driver_set_result.scalar_one_or_none()
            if not driver_set:
                return {
                    "errors": [f"Driver set '{state.request.driver_set_name}' not found"],
                    "current_agent": self.name,
                }

            if driver_set.type != "bigquery":
                return {
                    "errors": [f"Driver set must be BigQuery type (found: {driver_set.type})"],
                    "current_agent": self.name,
                }

            self.log(f"  Driver Set: {driver_set.name}")
            self.log(f"  Source Project: {driver_set.database_name}")
            self.log(f"  Source Dataset: {driver_set.schema_name}")

            # Generate table name
            table_name = self._generate_table_name(state.request.market, state.thread_id or "unknown")
            self.log("")
            self.log(f"→ Preparing feature table: {table_name}")

            # Build schema for BigQuery table
            self.log(f"  Building schema from {len(state.selected_features)} selected features...")
            schema_fields = []
            feature_columns = []
            sql_expressions = []

            for selected_feature in state.selected_features:
                feature_name = selected_feature.name
                feature_columns.append(feature_name)

                # Map to SQL expression
                sql_expr = self._map_feature_to_sql(feature_name)
                sql_expressions.append(sql_expr)

                # Create BigQuery SchemaField
                field_type = self._get_bigquery_type(selected_feature.feature_type)
                safe_col_name = self._sanitize_column_name(feature_name)
                schema_fields.append(
                    bigquery.SchemaField(safe_col_name, field_type, mode="NULLABLE")
                )

            # Add created_at timestamp field
            schema_fields.append(
                bigquery.SchemaField("created_at", "TIMESTAMP", mode="NULLABLE")
            )
            self.log(f"  ✓ Schema built: {len(schema_fields)} total columns")

            # Create BigQuery client for FEATURE STORE
            # Use driver set's project_id if feature store project not specified
            self.log("")
            self.log("→ Initializing feature store connection...")
            fs_project = settings.feature_store_bigquery_project or driver_set.project_id
            fs_dataset = settings.feature_store_bigquery_dataset
            self.log(f"  Feature Store Project: {fs_project}")
            self.log(f"  Feature Store Dataset: {fs_dataset}")

            fs_client = BigQueryClientManager(
                project_id=fs_project,
                dataset=fs_dataset,
                credentials_path=settings.feature_store_bigquery_credentials,
            )

            # Ensure feature store dataset exists
            fs_client.create_dataset_if_not_exists()

            # Drop table if exists and create new one
            full_table_id = f"{fs_client.project_id}.{fs_client.dataset}.{table_name}"
            self.log("")
            self.log(f"→ Creating BigQuery table: {table_name}")
            try:
                fs_client.client.delete_table(full_table_id, not_found_ok=True)
            except Exception as e:
                pass  # Table doesn't exist, continue

            # Create table
            fs_client.create_table(table_name, schema_fields, exists_ok=False)
            self.log(f"  ✓ Table created: {full_table_id}")

            # Check if we have a temp table (optimized path) or need to query source (simple path)
            self.log("")
            if state.temp_table_name:
                # OPTIMIZED PATH: Read from temp table (no re-query of source)
                self.log("→ Execution Mode: OPTIMIZED (Using Temp Table)")
                self.log(f"  Temp Table: {state.temp_table_name}")
                self.log(f"  No re-query of source data")

                # Create client for reading temp table
                source_client = BigQueryClientManager(
                    project_id=driver_set.project_id,
                    dataset=driver_set.dataset,
                    credentials_path=driver_set.credentials_path,
                )

                # Build SELECT clause with feature expressions applied to temp table
                # Replace "transactions." prefix with "t." for temp table alias
                select_clause = ", ".join(
                    f"{expr.replace('transactions.', 't.')} AS {self._sanitize_column_name(col)}"
                    for expr, col in zip(sql_expressions, feature_columns)
                )

                # Query temp table (already filtered by market and date range)
                query_sql = f"""
                SELECT {select_clause}
                FROM `{driver_set.database_name}.{driver_set.schema_name}.{state.temp_table_name}` AS t
                ORDER BY t.transaction_date
                """

                params = {}
                self.log("")
                self.log("→ Querying temp table for feature calculations...")
                rows = source_client.execute_query(query_sql, params, use_cache=False)

            else:
                # SIMPLE PATH: Query source directly (backward compatible)
                self.log("→ Execution Mode: SIMPLE (Querying Source)")
                self.log(f"  Source Database: {driver_set.database_name}")
                self.log(f"  Limit: 10,000 rows")

                source_client = BigQueryClientManager(
                    project_id=driver_set.project_id,
                    dataset=driver_set.dataset,
                    credentials_path=driver_set.credentials_path,
                )

                # Build SELECT clause
                select_clause = ", ".join(
                    f"{expr} AS {self._sanitize_column_name(col)}"
                    for expr, col in zip(sql_expressions, feature_columns)
                )

                # Build query for source data
                query_sql = f"""
                SELECT {select_clause}
                FROM `{driver_set.database_name}.{driver_set.schema_name}.transactions` AS transactions
                JOIN `{driver_set.database_name}.{driver_set.schema_name}.markets` AS markets
                    ON transactions.market_id = markets.id
                WHERE markets.code = @market
                  AND transactions.transaction_date >= @start_date
                  AND transactions.transaction_date <= @end_date
                ORDER BY transactions.transaction_date
                LIMIT 10000
                """

                # Execute query on source
                params = {
                    "market": state.request.market,
                    "start_date": state.request.start_date,
                    "end_date": state.request.end_date,
                }

                self.log("")
                self.log("→ Querying source database for feature calculations...")
                rows = source_client.execute_query(query_sql, params, use_cache=False)

            if not rows:
                return {
                    "errors": [f"No data found for market {state.request.market}"],
                    "current_agent": self.name,
                }

            self.log(f"  ✓ Query complete: {len(rows):,} rows retrieved")

            # Prepare rows for BigQuery insert
            # Convert Decimals and datetimes for JSON serialization
            self.log("")
            self.log("→ Preparing rows for insertion...")
            from decimal import Decimal
            from datetime import datetime as dt

            current_time = datetime.utcnow().isoformat()
            for row in rows:
                # Convert all Decimal and datetime values for JSON serialization
                for key, value in row.items():
                    if isinstance(value, Decimal):
                        row[key] = float(value)
                    elif isinstance(value, dt):
                        row[key] = value.isoformat()
                row["created_at"] = current_time
            self.log(f"  ✓ Prepared {len(rows):,} rows for insertion")

            # Batch insert into feature store table using PARALLEL inserts (80-90% faster)
            self.log("")
            self.log(f"→ Inserting rows into feature store (parallel batches)...")
            self.log(f"  Target Table: {table_name}")
            self.log(f"  Batch Size: {settings.bigquery_batch_size:,} rows")
            from app.utils.parallel_executor import ParallelExecutor
            executor = ParallelExecutor(fs_client.client, agent_name=self.name)
            inserted_count = await executor.execute_batch_insert_parallel(
                f"{fs_client.project_id}.{fs_client.dataset}.{table_name}",
                rows,
                batch_size=settings.bigquery_batch_size
            )
            self.log(f"  ✓ Insert complete: {inserted_count:,} rows")

            # Build extraction metadata
            extraction_queries = {
                "main_query": query_sql,
                "feature_mappings": {
                    col: self._map_feature_to_sql(col) for col in feature_columns
                },
                "filters": {
                    "market": state.request.market,
                    "start_date": state.request.start_date.isoformat(),
                    "end_date": state.request.end_date.isoformat(),
                },
                "row_count": len(rows),
            }

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Feature Materialization")
            self.log(f"  Feature Table: {table_name}")
            self.log(f"  Full Table ID: {full_table_id}")
            self.log(f"  Features Materialized: {len(feature_columns)}")
            self.log(f"  Rows Inserted: {inserted_count:,}")
            self.log(f"  Execution Mode: {'Optimized (Temp Table)' if state.temp_table_name else 'Simple (Source Query)'}")
            self.log("=" * 60)

            return {
                "data_table_name": table_name,
                "feature_columns": feature_columns,
                "extraction_queries": extraction_queries,
                "snapshot_taken_at": datetime.utcnow(),
                "snapshot_row_count": len(rows),
                "current_agent": self.name,
            }

        except Exception as e:
            self.log(f"❌ Error materializing BigQuery features: {e}")
            import traceback
            traceback.print_exc()
            return {
                "errors": [f"BigQuery feature materialization error: {str(e)}"],
                "current_agent": self.name,
            }

    def _generate_table_name(self, market: str, thread_id: str) -> str:
        """Generate a unique table name for the feature pack."""
        # Use thread_id which contains market_timestamp_uuid
        safe_id = re.sub(r'[^a-zA-Z0-9_]', '_', thread_id.lower())
        return f"fp_{safe_id}"

    def _sanitize_column_name(self, name: str) -> str:
        """Sanitize feature name for use as column name."""
        return re.sub(r'[^a-zA-Z0-9_]', '_', name.lower())

    def _get_bigquery_type(self, feature_type: str) -> str:
        """Map feature type to BigQuery column type."""
        type_map = {
            "numerical": "NUMERIC",
            "categorical": "STRING",  # BigQuery uses STRING not TEXT
            "boolean": "BOOL",  # BigQuery uses BOOL not BOOLEAN
            "temporal": "TIMESTAMP",  # BigQuery TIMESTAMP
        }
        return type_map.get(feature_type, "STRING")

    def _map_feature_to_sql(self, feature_name: str) -> str:
        """Map a feature name to its BigQuery SQL expression."""
        if feature_name in self.BIGQUERY_FEATURE_MAPPINGS:
            return self.BIGQUERY_FEATURE_MAPPINGS[feature_name]

        feature_lower = feature_name.lower()
        if feature_lower in self.BIGQUERY_FEATURE_MAPPINGS:
            return self.BIGQUERY_FEATURE_MAPPINGS[feature_lower]

        # Try without underscores
        feature_no_underscore = feature_lower.replace("_", "")
        for key, value in self.BIGQUERY_FEATURE_MAPPINGS.items():
            if key.replace("_", "") == feature_no_underscore:
                return value

        # Default: direct column reference
        return f"transactions.{feature_name}"
