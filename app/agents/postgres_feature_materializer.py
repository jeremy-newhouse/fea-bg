"""
PostgreSQL Feature Materializer Agent.

Creates a dedicated PostgreSQL table per feature pack with actual materialized data.
"""

from datetime import datetime
from typing import Any
import re

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import BaseAgent
from app.core.driver_connection import DriverSetConnectionManager
from app.core.feature_store_connection import FeatureStoreConnectionManager
from app.models import DriverSet
from app.schemas.feature_engineering import WorkflowState


class PostgresFeatureMaterializerAgent(BaseAgent):
    """
    PostgreSQL-specific agent that materializes actual feature data into dedicated tables.

    Creates one PostgreSQL table per feature pack with columns for each feature.
    Uses PostgreSQL-specific SQL syntax (LN, POW, EXTRACT).
    """

    # Feature name to PostgreSQL SQL expression mapping
    POSTGRES_FEATURE_MAPPINGS = {
        "amount": "transactions.amount",
        "transaction_amount": "transactions.amount",
        "quantity": "transactions.quantity",
        "risk_score": "transactions.risk_score",
        "payment_method": "transactions.payment_method",
        "status": "transactions.status",
        "is_fraudulent": "transactions.is_fraudulent",
        "transaction_date": "transactions.transaction_date",
        "transaction_hour": "EXTRACT(HOUR FROM transactions.transaction_date)",
        "transaction_day_of_week": "EXTRACT(DOW FROM transactions.transaction_date)",
        "transaction_month": "EXTRACT(MONTH FROM transactions.transaction_date)",
        "log_amount": "LN(transactions.amount + 1)",
        "amount_squared": "POW(transactions.amount, 2)",
        "risk_amount_ratio": "transactions.risk_score * transactions.amount",
        "is_high_risk": "CASE WHEN transactions.risk_score > 50 THEN 1 ELSE 0 END",
        "is_large_transaction": "CASE WHEN transactions.amount > 1000 THEN 1 ELSE 0 END",
    }

    def __init__(self, llm: Any, db: AsyncSession):
        super().__init__(llm, "PostgresFeatureMaterializer")
        self.db = db

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        """
        Materialize feature data into a dedicated table.
        """
        self.log("=" * 60)
        self.log(
            f"STARTING: PostgreSQL Feature Materialization | "
            f"Features: {len(state.selected_features) if state.selected_features else 0}"
        )
        self.log("=" * 60)

        try:
            if not state.selected_features:
                return {
                    "errors": ["No selected features to materialize"],
                    "current_agent": self.name,
                }

            # Get driver set
            driver_set_result = await self.db.execute(
                select(DriverSet).where(DriverSet.name == state.request.driver_set_name)
            )
            driver_set = driver_set_result.scalar_one_or_none()
            if not driver_set:
                return {
                    "errors": [f"Driver set '{state.request.driver_set_name}' not found"],
                    "current_agent": self.name,
                }

            self.log(f"✓ Driver set loaded: {driver_set.name}")

            # Generate table name
            table_name = self._generate_table_name(state.request.market, state.thread_id or "unknown")
            self.log("")
            self.log(f"→ Creating feature table: {table_name}")
            self.log(f"  Features to materialize: {len(state.selected_features)}")

            # Build column definitions
            column_defs = []
            feature_columns = []
            sql_expressions = []

            for selected_feature in state.selected_features:
                feature_name = selected_feature.name
                feature_columns.append(feature_name)

                # Map to SQL expression
                sql_expr = self._map_feature_to_sql(feature_name)
                sql_expressions.append(sql_expr)

                # Determine column type
                col_type = self._get_column_type(selected_feature.feature_type)
                safe_col_name = self._sanitize_column_name(feature_name)
                column_defs.append(f"{safe_col_name} {col_type}")

            # Create table in feature store database
            async for fs_db in FeatureStoreConnectionManager.get_session():
                self.log("")
                self.log("→ Creating table in feature store...")

                # Drop table if exists
                await fs_db.execute(text(f"DROP TABLE IF EXISTS {table_name} CASCADE"))

                # Create table
                create_sql = f"""
                CREATE TABLE {table_name} (
                    id SERIAL PRIMARY KEY,
                    {', '.join(column_defs)},
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
                await fs_db.execute(text(create_sql))
                await fs_db.commit()
                self.log(f"✓ Table created: {table_name}")
                self.log(f"  Columns: {len(column_defs) + 2}")  # +2 for id and created_at

                # Now materialize data from source
                async for driver_session in DriverSetConnectionManager.get_session(driver_set):
                    self.log("")
                    self.log("→ Querying source data...")
                    self.log(f"  Market: {state.request.market}")
                    self.log(f"  Date Range: {state.request.start_date.date()} to {state.request.end_date.date()}")

                    # Build SELECT clause
                    select_clause = ", ".join(
                        f"{expr} AS {self._sanitize_column_name(col)}"
                        for expr, col in zip(sql_expressions, feature_columns)
                    )

                    # Build query
                    query_sql = f"""
                    SELECT {select_clause}
                    FROM transactions
                    JOIN markets ON transactions.market_id = markets.id
                    WHERE markets.code = :market
                      AND transactions.transaction_date >= :start_date
                      AND transactions.transaction_date <= :end_date
                    ORDER BY transactions.transaction_date
                    LIMIT 10000
                    """

                    # Execute query on source
                    result = await driver_session.execute(
                        text(query_sql),
                        {
                            "market": state.request.market,
                            "start_date": state.request.start_date,
                            "end_date": state.request.end_date,
                        }
                    )
                    rows = result.fetchall()

                    if not rows:
                        self.log("❌ No data found")
                        return {
                            "errors": [f"No data found for market {state.request.market}"],
                            "current_agent": self.name,
                        }

                    self.log(f"✓ Source query complete: {len(rows):,} rows retrieved")

                    # Insert into feature store table
                    self.log("")
                    self.log("→ Inserting feature data into table...")

                    safe_cols = [self._sanitize_column_name(c) for c in feature_columns]
                    insert_sql = f"""
                    INSERT INTO {table_name} ({', '.join(safe_cols)})
                    VALUES ({', '.join([f':col{i}' for i in range(len(safe_cols))])})
                    """

                    for row in rows:
                        # Convert values to appropriate types based on column definitions
                        params = {}
                        for i, (val, feature) in enumerate(zip(row, state.selected_features)):
                            if val is None:
                                params[f"col{i}"] = None
                            elif self._get_column_type(feature.feature_type) == "TEXT":
                                # Convert to string for categorical features
                                params[f"col{i}"] = str(val)
                            else:
                                params[f"col{i}"] = val
                        await fs_db.execute(text(insert_sql), params)

                    await fs_db.commit()
                    self.log(f"✓ Data insertion complete: {len(rows):,} rows inserted")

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
                    self.log("COMPLETE: PostgreSQL Feature Materialization")
                    self.log(f"  Table Name: {table_name}")
                    self.log(f"  Rows Materialized: {len(rows):,}")
                    self.log(f"  Features: {len(feature_columns)}")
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
            self.log(f"❌ Error materializing PostgreSQL features: {e}")
            import traceback
            traceback.print_exc()
            return {
                "errors": [f"Feature materialization error: {str(e)}"],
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

    def _get_column_type(self, feature_type: str) -> str:
        """Map feature type to PostgreSQL column type."""
        type_map = {
            "numerical": "NUMERIC",
            "categorical": "TEXT",
            "boolean": "BOOLEAN",
            "temporal": "TIMESTAMPTZ",  # Use TIMESTAMPTZ to handle timezone-aware datetimes
        }
        return type_map.get(feature_type, "TEXT")

    def _map_feature_to_sql(self, feature_name: str) -> str:
        """Map a feature name to its PostgreSQL SQL expression."""
        if feature_name in self.POSTGRES_FEATURE_MAPPINGS:
            return self.POSTGRES_FEATURE_MAPPINGS[feature_name]

        feature_lower = feature_name.lower()
        if feature_lower in self.POSTGRES_FEATURE_MAPPINGS:
            return self.POSTGRES_FEATURE_MAPPINGS[feature_lower]

        # Try without underscores
        feature_no_underscore = feature_lower.replace("_", "")
        for key, value in self.POSTGRES_FEATURE_MAPPINGS.items():
            if key.replace("_", "") == feature_no_underscore:
                return value

        # Default: direct column reference
        return f"transactions.{feature_name}"
