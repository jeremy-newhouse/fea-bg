"""
BigQuery Reporter Agent.

Generates the final feature engineering report and publishes to BigQuery Feature Store.
"""

import json
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from google.cloud import bigquery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.postgres_reporter import PostgresReporterAgent
from app.core.bigquery_client import BigQueryClientManager
from app.core.config import settings
from app.models import DriverSet
from app.schemas.feature_engineering import (
    FeatureEngineeringReport,
    WorkflowState,
)
from app.schemas.feature_store import (
    FeatureCreate,
    FeaturePackPublishRequest,
)


class BigQueryReporterAgent(PostgresReporterAgent):
    """
    Reporter Agent variant that publishes to BigQuery Feature Store.

    Inherits markdown generation logic from PostgresReporterAgent,
    overrides only the Feature Store publishing logic.
    Includes cleanup of temporary tables from source dataset.
    """

    def __init__(self, llm: Any, db: AsyncSession):
        """
        Initialize the BigQuery Reporter Agent.

        Args:
            llm: Language model (not used for this agent, but kept for consistency)
            db: Database session for app database (DriverSet lookups)
        """
        super().__init__(llm)
        self.name = "BigQueryReporter"  # Override agent name
        self.db = db

    async def _publish_to_feature_store(
        self, state: WorkflowState, report: FeatureEngineeringReport, markdown_path: str
    ) -> dict[str, Any]:
        """
        Publish feature pack to BigQuery Feature Store.

        Args:
            state: Current workflow state
            report: Generated report
            markdown_path: Path to markdown file

        Returns:
            Dictionary with publication result
        """
        self.log("=" * 60)
        self.log(
            f"STARTING: BigQuery Reporter | Market: {state.request.market} | "
            f"Features: {len(report.selected_features)}"
        )
        self.log("=" * 60)

        try:
            # Read markdown content
            self.log("")
            self.log("→ Loading report markdown...")
            markdown_content = Path(markdown_path).read_text()
            self.log(f"  Report Size: {len(markdown_content):,} characters")

            # Generate semantic version (simple incrementing for now)
            version = "1.0.0"

            # Create BigQuery client for feature store
            self.log("")
            self.log("→ Connecting to BigQuery Feature Store...")
            self.log(f"  Project: {settings.feature_store_bigquery_project}")
            self.log(f"  Dataset: {settings.feature_store_bigquery_dataset}")

            bq_client = BigQueryClientManager(
                project_id=settings.feature_store_bigquery_project,
                dataset=settings.feature_store_bigquery_dataset,
                credentials_path=settings.feature_store_bigquery_credentials,
            )

            # Ensure feature store dataset exists
            bq_client.create_dataset_if_not_exists()

            # Ensure feature store tables exist
            self.log("")
            self.log("→ Ensuring feature store tables exist...")
            self._ensure_feature_store_tables(bq_client)
            self.log("  ✓ Tables ready: feature_packs, features, feature_pack_reports")

            # Build features list
            self.log("")
            self.log("→ Building feature metadata...")
            features_data = []
            for selected_feature in report.selected_features:
                # Find corresponding simulated feature for stats
                simulated = next(
                    (
                        s
                        for s in report.simulated_features
                        if s.name == selected_feature.name
                    ),
                    None,
                )

                # Determine data type based on feature type
                if selected_feature.feature_type == "numerical":
                    data_type = "float"
                elif selected_feature.feature_type == "categorical":
                    data_type = "string"
                elif selected_feature.feature_type == "boolean":
                    data_type = "boolean"
                else:
                    data_type = "string"

                # Build stats dictionary
                stats = {}
                if simulated:
                    stats = {
                        "mean": float(simulated.mean_value),
                        "std": float(simulated.std_dev),
                        "min": float(simulated.min_value),
                        "max": float(simulated.max_value),
                        "distribution": "normal",
                        "sample_size": len(simulated.sample_values),
                    }

                # Find validation issues for this feature
                feature_issues = [
                    issue
                    for issue in report.validation.issues
                    if selected_feature.name in issue
                ]

                features_data.append({
                    "name": selected_feature.name,
                    "feature_type": selected_feature.feature_type,
                    "importance_score": float(selected_feature.importance_score),
                    "rationale": selected_feature.selection_reason,
                    "data_type": data_type,
                    "nullable": True,
                    "stats": stats,
                    "validation_score": float(report.validation.quality_score),
                    "quality_issues": feature_issues if feature_issues else None,
                })

            self.log(f"  ✓ Metadata built for {len(features_data)} features")

            # Log table information
            if state.data_table_name:
                self.log(f"  Materialized Table: {state.data_table_name} ({state.snapshot_row_count:,} rows)")
            else:
                self.log("  ⚠️ No materialized data table found")

            # Check for existing version
            self.log("")
            self.log("→ Checking for existing feature pack versions...")
            feature_pack_name = f"{state.request.market}_Market_Features"
            check_query = f"""
                SELECT id, version
                FROM `{bq_client.project_id}.{bq_client.dataset}.feature_packs`
                WHERE name = @name
                ORDER BY created_at DESC
                LIMIT 1
            """
            existing_packs = bq_client.execute_query(
                check_query,
                {"name": feature_pack_name},
                use_cache=False,
            )

            if existing_packs:
                # Auto-increment patch version
                major, minor, patch = version.split(".")
                version = f"{major}.{minor}.{int(patch) + 1}"
                self.log(f"  Existing pack found - incrementing version to {version}")
            else:
                self.log(f"  No existing pack - using initial version {version}")

            # Create feature pack record
            self.log("")
            self.log("→ Publishing to BigQuery Feature Store...")
            feature_pack_id = str(uuid.uuid4())
            current_time = datetime.utcnow().isoformat()

            feature_pack_row = {
                "id": feature_pack_id,
                "name": feature_pack_name,
                "version": version,
                "description": f"Feature pack for {state.request.market} market",
                "market": state.request.market,
                "status": "published",
                "driver_set_name": state.request.driver_set_name,
                "start_date": state.request.start_date.isoformat(),
                "end_date": state.request.end_date.isoformat(),
                "thread_id": state.thread_id,
                "workflow_execution_time": float(report.execution_time_seconds),
                "snapshot_taken_at": (
                    state.snapshot_taken_at.isoformat()
                    if state.snapshot_taken_at
                    else None
                ),
                "snapshot_row_count": state.snapshot_row_count,
                "extraction_queries": json.dumps(state.extraction_queries) if state.extraction_queries else None,
                "feature_columns": json.dumps(state.feature_columns) if state.feature_columns else None,
                "data_table_name": state.data_table_name,
                "created_at": current_time,
                "updated_at": current_time,
                "published_at": current_time,
            }

            # Insert feature pack
            self.log(f"  Writing feature pack record...")
            bq_client.insert_rows_batch("feature_packs", [feature_pack_row])
            self.log(f"  ✓ Feature pack created: {feature_pack_id}")

            # Insert features
            self.log(f"  Writing {len(features_data)} feature records...")
            feature_rows = []
            for feature_data in features_data:
                feature_row = {
                    "id": str(uuid.uuid4()),
                    "feature_pack_id": feature_pack_id,
                    "name": feature_data["name"],
                    "feature_type": feature_data["feature_type"],
                    "importance_score": feature_data["importance_score"],
                    "rationale": feature_data["rationale"],
                    "data_type": feature_data["data_type"],
                    "nullable": feature_data["nullable"],
                    "stats": json.dumps(feature_data["stats"]) if feature_data["stats"] else None,
                    "validation_score": feature_data["validation_score"],
                    "quality_issues": (
                        json.dumps(feature_data["quality_issues"])
                        if feature_data["quality_issues"]
                        else None
                    ),
                    "created_at": current_time,
                }
                feature_rows.append(feature_row)

            if feature_rows:
                bq_client.insert_rows_batch("features", feature_rows)
                self.log(f"  ✓ Features inserted: {len(feature_rows)}")

            # Insert report
            self.log("  Writing report content...")
            report_row = {
                "id": str(uuid.uuid4()),
                "feature_pack_id": feature_pack_id,
                "report_content": markdown_content,
                "report_format": "markdown",
                "created_at": current_time,
            }
            bq_client.insert_rows_batch("feature_pack_reports", [report_row])
            self.log("  ✓ Report inserted")

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Feature Pack Publication")
            self.log(f"  Pack ID: {feature_pack_id}")
            self.log(f"  Name: {feature_pack_name}")
            self.log(f"  Version: {version}")
            self.log(f"  Status: published")
            self.log(f"  Features: {len(feature_rows)}")
            self.log(f"  Data Table: {state.data_table_name or 'N/A'}")
            self.log(f"  Thread ID: {state.thread_id}")
            self.log("=" * 60)

            # Cleanup temporary tables from source dataset
            await self._cleanup_temp_tables(state, bq_client)

            return {
                "feature_pack_id": feature_pack_id,
                "name": feature_pack_row["name"],
                "version": version,
                "status": "published",
            }

        except Exception as e:
            self.log(f"❌ Error publishing to BigQuery feature store: {e}")
            import traceback
            traceback.print_exc()
            return {"error": str(e)}

    def _ensure_feature_store_tables(self, bq_client: BigQueryClientManager) -> None:
        """
        Ensure BigQuery feature store tables exist.

        Args:
            bq_client: BigQuery client manager
        """
        # Feature packs table schema
        feature_packs_schema = [
            bigquery.SchemaField("id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("version", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("description", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("market", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("driver_set_name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("start_date", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("end_date", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("thread_id", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("workflow_execution_time", "NUMERIC", mode="NULLABLE"),
            bigquery.SchemaField("snapshot_taken_at", "TIMESTAMP", mode="NULLABLE"),
            bigquery.SchemaField("snapshot_row_count", "INTEGER", mode="NULLABLE"),
            bigquery.SchemaField("extraction_queries", "STRING", mode="NULLABLE"),  # JSON string
            bigquery.SchemaField("feature_columns", "STRING", mode="NULLABLE"),  # JSON string
            bigquery.SchemaField("data_table_name", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("published_at", "TIMESTAMP", mode="NULLABLE"),
        ]

        # Features table schema
        features_schema = [
            bigquery.SchemaField("id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("feature_pack_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("feature_type", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("importance_score", "NUMERIC", mode="NULLABLE"),
            bigquery.SchemaField("rationale", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("data_type", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("nullable", "BOOL", mode="REQUIRED"),
            bigquery.SchemaField("stats", "STRING", mode="NULLABLE"),  # JSON string
            bigquery.SchemaField("validation_score", "NUMERIC", mode="NULLABLE"),
            bigquery.SchemaField("quality_issues", "STRING", mode="NULLABLE"),  # JSON string
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
        ]

        # Feature pack reports table schema
        reports_schema = [
            bigquery.SchemaField("id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("feature_pack_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("report_content", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("report_format", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
        ]

        # Create tables
        try:
            bq_client.create_table("feature_packs", feature_packs_schema, exists_ok=True)
            bq_client.create_table("features", features_schema, exists_ok=True)
            bq_client.create_table("feature_pack_reports", reports_schema, exists_ok=True)
            self.log("✓ Feature store tables ensured")
        except Exception as e:
            self.log(f"❌ Error ensuring feature store tables: {e}")
            raise

    async def _cleanup_temp_tables(
        self, state: WorkflowState, feature_store_client: BigQueryClientManager
    ) -> None:
        """
        Clean up temporary tables from source dataset after successful publication.

        This removes temporary tables created during the optimized processing path.
        Only runs if state.temp_table_name is present (optimized path only).

        Args:
            state: Current workflow state
            feature_store_client: BigQuery client for feature store (not used, separate client created for source)
        """
        # Only cleanup if temp table was created (optimized path)
        if not state.temp_table_name:
            self.log("")
            self.log("→ No temporary tables to clean up (simple path)")
            return

        try:
            self.log("")
            self.log("=" * 60)
            self.log("STARTING: Temporary Table Cleanup")
            self.log("=" * 60)

            # Fetch driver set configuration from app database
            self.log("")
            self.log("→ Loading source dataset configuration...")
            driver_set_result = await self.db.execute(
                select(DriverSet).where(
                    DriverSet.name == state.request.driver_set_name
                )
            )
            driver_set = driver_set_result.scalar_one_or_none()

            if not driver_set:
                self.log(f"⚠️  Warning: Driver set '{state.request.driver_set_name}' not found - cannot cleanup temp table")
                return

            self.log(f"  ✓ Driver set loaded: {driver_set.name}")
            self.log(f"  Project: {driver_set.database_name}")
            self.log(f"  Dataset: {driver_set.schema_name}")

            # Construct full table ID for temp table in source dataset
            temp_table_id = f"{driver_set.database_name}.{driver_set.schema_name}.{state.temp_table_name}"

            # Create BigQuery client for source dataset
            self.log("")
            self.log("→ Connecting to source dataset...")
            source_bq_client = bigquery.Client(
                project=driver_set.project_id,
                # Note: credentials loaded from environment (GOOGLE_APPLICATION_CREDENTIALS)
                # or from driver_set.credentials_path if we wanted to be explicit
            )

            # Delete the temporary table
            self.log("")
            self.log(f"→ Deleting temporary table: {temp_table_id}")
            source_bq_client.delete_table(temp_table_id, not_found_ok=True)
            self.log(f"  ✓ Temporary table deleted successfully")

            self.log("")
            self.log("=" * 60)
            self.log("COMPLETE: Temporary Table Cleanup")
            self.log(f"  Deleted: {state.temp_table_name}")
            self.log(f"  Source Dataset: {driver_set.database_name}.{driver_set.schema_name}")
            self.log("=" * 60)

        except Exception as e:
            # Log warning but don't fail the workflow - cleanup is best-effort
            self.log("")
            self.log(f"⚠️  Warning: Failed to cleanup temporary table '{state.temp_table_name}': {e}")
            self.log(f"  Note: Table may have already been deleted or expired (24-hour auto-cleanup)")
            import traceback
            traceback.print_exc()
