"""
Feature Store API Router.

Endpoints for managing feature packs in the feature store.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.feature_store_connection import FeatureStoreConnectionManager
from app.models.feature_store import (
    Feature,
    FeaturePack,
    FeaturePackReport,
)
from app.schemas.feature_store import (
    FeaturePackPublishRequest,
    FeaturePackPublishResponse,
    FeaturePackRead,
    FeaturePackWithDetails,
    FeatureRead,
    FeaturePackReportRead,
)

router = APIRouter(prefix="/api/v1/feature-store", tags=["feature-store"])


# ============================================================================
# Feature Pack Publishing (used by Reporter agent)
# ============================================================================


@router.post("/publish", response_model=FeaturePackPublishResponse)
async def publish_feature_pack(
    request: FeaturePackPublishRequest,
) -> FeaturePackPublishResponse:
    """
    Publish a feature pack to the feature store.

    This endpoint is used by the Reporter agent to automatically publish
    workflow results to the feature store.
    """
    async for db in FeatureStoreConnectionManager.get_session():
        try:
            # Check if feature pack with same name and version exists
            existing_result = await db.execute(
                select(FeaturePack).where(
                    FeaturePack.name == request.name,
                    FeaturePack.version == request.version,
                )
            )
            existing_pack = existing_result.scalar_one_or_none()

            if existing_pack:
                raise HTTPException(
                    status_code=409,
                    detail=f"Feature pack '{request.name}' version '{request.version}' already exists",
                )

            # Create feature pack with snapshot metadata
            feature_pack = FeaturePack(
                name=request.name,
                version=request.version,
                description=request.description,
                market=request.market,
                status="published",  # Auto-publish for now
                driver_set_name=request.driver_set_name,
                start_date=request.start_date,
                end_date=request.end_date,
                thread_id=request.thread_id,
                workflow_execution_time=request.workflow_execution_time,
                snapshot_taken_at=request.snapshot_taken_at,
                snapshot_row_count=request.snapshot_row_count,
                extraction_queries=request.extraction_queries,
                feature_columns=request.feature_columns,
                data_table_name=request.data_table_name,
                published_at=datetime.utcnow(),
            )
            db.add(feature_pack)
            await db.flush()  # Get the ID

            # Create features
            for feature_data in request.features:
                feature = Feature(
                    feature_pack_id=feature_pack.id,
                    name=feature_data.name,
                    feature_type=feature_data.feature_type,
                    importance_score=feature_data.importance_score,
                    rationale=feature_data.rationale,
                    data_type=feature_data.data_type,
                    nullable=feature_data.nullable,
                    stats=feature_data.stats,
                    validation_score=feature_data.validation_score,
                    quality_issues=feature_data.quality_issues,
                )
                db.add(feature)

            # Create report if provided
            if request.report_content:
                report = FeaturePackReport(
                    feature_pack_id=feature_pack.id,
                    report_content=request.report_content,
                    report_format="markdown",
                )
                db.add(report)

            await db.commit()
            await db.refresh(feature_pack)

            return FeaturePackPublishResponse(
                feature_pack_id=feature_pack.id,
                name=feature_pack.name,
                version=feature_pack.version,
                status=feature_pack.status,
                feature_count=len(request.features),
                row_count=request.snapshot_row_count or 0,
                data_table_name=feature_pack.data_table_name or "",
                message=f"Feature pack '{feature_pack.name}' v{feature_pack.version} published successfully",
            )

        except HTTPException:
            raise
        except Exception as e:
            await db.rollback()
            raise HTTPException(
                status_code=500, detail=f"Failed to publish feature pack: {str(e)}"
            )


# ============================================================================
# Feature Pack Retrieval
# ============================================================================


@router.get("/feature-packs", response_model=list[FeaturePackRead])
async def list_feature_packs(
    market: str | None = Query(None, description="Filter by market code"),
    status: str | None = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=200, description="Maximum number of results"),
    offset: int = Query(0, ge=0, description="Number of results to skip"),
) -> list[FeaturePackRead]:
    """
    List all feature packs with optional filtering.
    """
    async for db in FeatureStoreConnectionManager.get_session():
        query = select(FeaturePack).order_by(FeaturePack.created_at.desc())

        # Apply filters
        if market:
            query = query.where(FeaturePack.market == market)
        if status:
            query = query.where(FeaturePack.status == status)

        query = query.limit(limit).offset(offset)

        result = await db.execute(query)
        feature_packs = result.scalars().all()

        return [FeaturePackRead.model_validate(pack) for pack in feature_packs]


@router.get("/feature-packs/{feature_pack_id}", response_model=FeaturePackWithDetails)
async def get_feature_pack(feature_pack_id: UUID) -> FeaturePackWithDetails:
    """
    Get a specific feature pack with its features.
    """
    async for db in FeatureStoreConnectionManager.get_session():
        result = await db.execute(
            select(FeaturePack)
            .options(selectinload(FeaturePack.features))
            .where(FeaturePack.id == feature_pack_id)
        )
        feature_pack = result.scalar_one_or_none()

        if not feature_pack:
            raise HTTPException(
                status_code=404, detail=f"Feature pack {feature_pack_id} not found"
            )

        # Get feature count
        feature_count_result = await db.execute(
            select(func.count(Feature.id)).where(
                Feature.feature_pack_id == feature_pack_id
            )
        )
        feature_count = feature_count_result.scalar_one()

        # Get row count from actual feature table if it exists
        row_count = feature_pack.snapshot_row_count or 0
        if feature_pack.data_table_name:
            try:
                from sqlalchemy import text
                count_result = await db.execute(
                    text(f"SELECT COUNT(*) FROM {feature_pack.data_table_name}")
                )
                row_count = count_result.scalar_one()
            except Exception:
                # Table might not exist yet, use snapshot count
                row_count = feature_pack.snapshot_row_count or 0

        # Convert to response schema
        pack_dict = FeaturePackRead.model_validate(feature_pack).model_dump()
        pack_dict["features"] = [
            FeatureRead.model_validate(f) for f in feature_pack.features
        ]
        pack_dict["feature_count"] = feature_count
        pack_dict["row_count"] = row_count

        return FeaturePackWithDetails(**pack_dict)


@router.get(
    "/feature-packs/{feature_pack_id}/features", response_model=list[FeatureRead]
)
async def get_feature_pack_features(feature_pack_id: UUID) -> list[FeatureRead]:
    """
    Get all features for a specific feature pack.
    """
    async for db in FeatureStoreConnectionManager.get_session():
        # Verify pack exists
        pack_result = await db.execute(
            select(FeaturePack).where(FeaturePack.id == feature_pack_id)
        )
        if not pack_result.scalar_one_or_none():
            raise HTTPException(
                status_code=404, detail=f"Feature pack {feature_pack_id} not found"
            )

        # Get features
        result = await db.execute(
            select(Feature)
            .where(Feature.feature_pack_id == feature_pack_id)
            .order_by(Feature.importance_score.desc())
        )
        features = result.scalars().all()

        return [FeatureRead.model_validate(f) for f in features]


@router.get("/feature-packs/{feature_pack_id}/data")
async def get_feature_pack_data(
    feature_pack_id: UUID,
    limit: int = Query(100, ge=1, le=10000, description="Maximum number of rows"),
    offset: int = Query(0, ge=0, description="Number of rows to skip"),
) -> dict[str, Any]:
    """
    Get materialized feature data from the dedicated feature table.

    Returns denormalized feature data ready for ML model consumption.
    Each row contains actual feature values extracted from source transactions.
    """
    async for db in FeatureStoreConnectionManager.get_session():
        # Get feature pack
        pack_result = await db.execute(
            select(FeaturePack).where(FeaturePack.id == feature_pack_id)
        )
        feature_pack = pack_result.scalar_one_or_none()

        if not feature_pack:
            raise HTTPException(
                status_code=404, detail=f"Feature pack {feature_pack_id} not found"
            )

        if not feature_pack.data_table_name:
            raise HTTPException(
                status_code=404,
                detail=f"No materialized data table found for feature pack {feature_pack_id}"
            )

        # Query the dynamic feature table
        try:
            from sqlalchemy import text

            # Get total count
            count_result = await db.execute(
                text(f"SELECT COUNT(*) FROM {feature_pack.data_table_name}")
            )
            total_rows = count_result.scalar_one()

            # Get data rows
            data_result = await db.execute(
                text(f"""
                    SELECT * FROM {feature_pack.data_table_name}
                    ORDER BY id
                    LIMIT :limit OFFSET :offset
                """),
                {"limit": limit, "offset": offset}
            )
            rows = data_result.fetchall()

            # Convert to list of dictionaries
            columns = data_result.keys()
            data = [dict(zip(columns, row)) for row in rows]

            return {
                "feature_pack_id": str(feature_pack_id),
                "table_name": feature_pack.data_table_name,
                "total_rows": total_rows,
                "returned_rows": len(data),
                "offset": offset,
                "limit": limit,
                "feature_columns": feature_pack.feature_columns or [],
                "data": data,
            }

        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to query feature data table: {str(e)}"
            )


@router.get(
    "/feature-packs/{feature_pack_id}/report", response_model=FeaturePackReportRead
)
async def get_feature_pack_report(feature_pack_id: UUID) -> FeaturePackReportRead:
    """
    Get the markdown report for a feature pack.
    """
    async for db in FeatureStoreConnectionManager.get_session():
        result = await db.execute(
            select(FeaturePackReport).where(
                FeaturePackReport.feature_pack_id == feature_pack_id
            )
        )
        report = result.scalar_one_or_none()

        if not report:
            raise HTTPException(
                status_code=404,
                detail=f"Report not found for feature pack {feature_pack_id}",
            )

        return FeaturePackReportRead.model_validate(report)


# ============================================================================
# BigQuery Cleanup
# ============================================================================


@router.delete("/bigquery/cleanup")
async def cleanup_bigquery_feature_packs(
    confirm: bool = Query(
        False, description="Must be true to confirm deletion of all feature packs"
    ),
    include_temp_tables: bool = Query(
        True, description="Also delete temporary tables (temp_raw_data_*)"
    ),
) -> dict[str, Any]:
    """
    Delete all feature pack tables from BigQuery feature store.

    This endpoint removes ALL feature pack tables (fp_*) and optionally
    temporary tables (temp_*) from the BigQuery fea_store dataset.

    **WARNING:** This is a destructive operation and cannot be undone!

    Args:
        confirm: Must be set to true to confirm deletion
        include_temp_tables: If true, also deletes temporary tables

    Returns:
        Summary of deleted tables
    """
    from app.core.config import settings
    from app.core.bigquery_client import BigQueryClientManager

    if not confirm:
        raise HTTPException(
            status_code=400,
            detail="Must set confirm=true to delete all feature packs. This is a destructive operation!",
        )

    # Check if BigQuery feature store is configured
    if not settings.feature_store_bigquery_project or not settings.feature_store_bigquery_dataset:
        raise HTTPException(
            status_code=400,
            detail="BigQuery feature store is not configured. Check FEATURE_STORE_BIGQUERY_PROJECT and FEATURE_STORE_BIGQUERY_DATASET settings.",
        )

    try:
        # Create BigQuery client for feature store
        bq_client = BigQueryClientManager(
            project_id=settings.feature_store_bigquery_project,
            dataset=settings.feature_store_bigquery_dataset,
            credentials_path=settings.feature_store_bigquery_credentials,
        )

        # Get the raw BigQuery client
        from google.cloud import bigquery
        client = bigquery.Client(
            project=settings.feature_store_bigquery_project
        )

        # List all tables in the dataset
        dataset_ref = f"{settings.feature_store_bigquery_project}.{settings.feature_store_bigquery_dataset}"
        tables = list(client.list_tables(dataset_ref))

        # Filter for feature pack and temp tables
        fp_tables = []
        temp_tables = []

        for table in tables:
            if table.table_id.startswith("fp_"):
                fp_tables.append(table.table_id)
            elif table.table_id.startswith("temp_") and include_temp_tables:
                temp_tables.append(table.table_id)

        # Delete feature pack tables
        deleted_fp = []
        failed_fp = []
        for table_id in fp_tables:
            try:
                table_ref = f"{dataset_ref}.{table_id}"
                client.delete_table(table_ref)
                deleted_fp.append(table_id)
            except Exception as e:
                failed_fp.append({"table": table_id, "error": str(e)})

        # Delete temp tables
        deleted_temp = []
        failed_temp = []
        for table_id in temp_tables:
            try:
                table_ref = f"{dataset_ref}.{table_id}"
                client.delete_table(table_ref)
                deleted_temp.append(table_id)
            except Exception as e:
                failed_temp.append({"table": table_id, "error": str(e)})

        return {
            "status": "success",
            "dataset": dataset_ref,
            "feature_pack_tables": {
                "found": len(fp_tables),
                "deleted": len(deleted_fp),
                "failed": len(failed_fp),
                "deleted_tables": deleted_fp,
                "failed_tables": failed_fp,
            },
            "temp_tables": {
                "found": len(temp_tables),
                "deleted": len(deleted_temp),
                "failed": len(failed_temp),
                "deleted_tables": deleted_temp,
                "failed_tables": failed_temp,
            },
            "total_deleted": len(deleted_fp) + len(deleted_temp),
            "message": f"Deleted {len(deleted_fp)} feature pack tables and {len(deleted_temp)} temp tables from BigQuery",
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to cleanup BigQuery feature packs: {str(e)}",
        )


# ============================================================================
# Health Check
# ============================================================================


@router.get("/health/check")
async def health_check() -> dict[str, Any]:
    """
    Health check for feature store API.
    """
    try:
        async for db in FeatureStoreConnectionManager.get_session():
            # Test connection
            result = await db.execute(select(func.count(FeaturePack.id)))
            count = result.scalar_one()

            return {
                "status": "healthy",
                "feature_store": "connected",
                "feature_pack_count": count,
            }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Feature store connection failed: {str(e)}",
        )
