"""
Feature Store Schemas.

Pydantic schemas for feature store API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


# ============================================================================
# Feature Schemas
# ============================================================================


class FeatureBase(BaseModel):
    """Base schema for Feature."""

    name: str = Field(..., description="Feature name")
    feature_type: str = Field(
        ..., description="Feature type: numerical, categorical, boolean"
    )
    importance_score: float | None = Field(
        None, ge=0, le=1, description="Feature importance score (0-1)"
    )
    rationale: str | None = Field(None, description="Rationale for feature selection")
    data_type: str | None = Field(
        None, description="Data type: int, float, string, boolean"
    )
    nullable: bool = Field(True, description="Whether feature can be null")
    stats: dict[str, Any] | None = Field(
        None,
        description="Feature statistics: mean, std, min, max, percentiles, distribution",
    )
    validation_score: float | None = Field(
        None, ge=0, le=1, description="Feature validation score (0-1)"
    )
    quality_issues: list[str] | None = Field(
        None, description="Array of quality issues"
    )


class FeatureCreate(FeatureBase):
    """Schema for creating a new feature."""

    pass


class FeatureRead(FeatureBase):
    """Schema for reading a feature."""

    id: UUID
    feature_pack_id: UUID
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================================================
# Feature Pack Report Schemas
# ============================================================================


class FeaturePackReportBase(BaseModel):
    """Base schema for FeaturePackReport."""

    report_content: str = Field(..., description="Full markdown report content")
    report_format: str = Field(
        default="markdown", description="Report format (e.g., markdown, html)"
    )


class FeaturePackReportCreate(FeaturePackReportBase):
    """Schema for creating a new feature pack report."""

    pass


class FeaturePackReportRead(FeaturePackReportBase):
    """Schema for reading a feature pack report."""

    id: UUID
    feature_pack_id: UUID
    created_at: datetime

    class Config:
        from_attributes = True


# ============================================================================
# Feature Pack Schemas
# ============================================================================


class FeaturePackBase(BaseModel):
    """Base schema for FeaturePack."""

    name: str = Field(..., description="Feature pack name", max_length=200)
    version: str = Field(
        ..., description="Semantic version (e.g., 1.0.0)", max_length=20
    )
    description: str | None = Field(None, description="Feature pack description")
    market: str = Field(..., description="Market code (e.g., US, MX)", max_length=10)
    status: str = Field(
        default="draft",
        description="Status: draft, published, deprecated, archived",
    )
    driver_set_name: str = Field(
        ..., description="Driver set used to generate features"
    )
    start_date: datetime = Field(..., description="Start date of data range")
    end_date: datetime = Field(..., description="End date of data range")
    thread_id: str | None = Field(None, description="LangGraph workflow thread ID")
    workflow_execution_time: float | None = Field(
        None, description="Workflow execution time in seconds"
    )
    snapshot_taken_at: datetime | None = Field(
        None, description="When the actual data snapshot was taken"
    )
    snapshot_row_count: int | None = Field(
        None, description="Number of rows in the snapshot"
    )
    extraction_queries: dict[str, Any] | None = Field(
        None, description="SQL queries used to extract actual data"
    )
    feature_columns: list[str] | None = Field(
        None, description="Ordered list of feature column names"
    )
    data_table_name: str | None = Field(
        None, description="Name of the table containing materialized feature data"
    )


class FeaturePackCreate(FeaturePackBase):
    """Schema for creating a new feature pack."""

    pass


class FeaturePackUpdate(BaseModel):
    """Schema for updating a feature pack."""

    name: str | None = None
    version: str | None = None
    description: str | None = None
    status: str | None = None


class FeaturePackRead(FeaturePackBase):
    """Schema for reading a feature pack."""

    id: UUID
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None

    class Config:
        from_attributes = True


class FeaturePackWithDetails(FeaturePackRead):
    """Schema for reading a feature pack with related data."""

    features: list[FeatureRead] = Field(
        default_factory=list, description="Features in this pack"
    )
    feature_count: int = Field(0, description="Number of features")
    row_count: int = Field(0, description="Number of data rows in feature table")


# ============================================================================
# Feature Pack Publish Request
# ============================================================================


class FeaturePackPublishRequest(BaseModel):
    """
    Request schema for publishing a feature pack to the feature store.

    Used by the Reporter agent to publish workflow results.
    """

    # Feature pack metadata
    name: str = Field(..., description="Feature pack name")
    version: str = Field(..., description="Semantic version (e.g., 1.0.0)")
    description: str | None = Field(None, description="Feature pack description")
    market: str = Field(..., description="Market code")
    driver_set_name: str = Field(..., description="Driver set name")
    start_date: datetime = Field(..., description="Start date of data range")
    end_date: datetime = Field(..., description="End date of data range")
    thread_id: str | None = Field(None, description="LangGraph workflow thread ID")
    workflow_execution_time: float | None = Field(
        None, description="Workflow execution time in seconds"
    )

    # Snapshot metadata
    snapshot_taken_at: datetime | None = Field(
        None, description="When the actual data snapshot was taken"
    )
    snapshot_row_count: int | None = Field(
        None, description="Number of rows in the snapshot"
    )
    extraction_queries: dict[str, Any] | None = Field(
        None, description="SQL queries used to extract actual data"
    )
    feature_columns: list[str] | None = Field(
        None, description="Ordered list of feature column names"
    )
    data_table_name: str | None = Field(
        None, description="Name of the table containing materialized feature data"
    )

    # Features
    features: list[FeatureCreate] = Field(
        ..., description="List of features in the pack"
    )

    # Report
    report_content: str | None = Field(
        None, description="Markdown report content"
    )

    # Note: Actual feature data is stored in a separate table named in data_table_name


class FeaturePackPublishResponse(BaseModel):
    """Response schema for feature pack publication."""

    feature_pack_id: UUID = Field(..., description="Published feature pack ID")
    name: str
    version: str
    status: str
    feature_count: int
    row_count: int
    data_table_name: str = Field(..., description="Name of table containing feature data")
    message: str = Field(..., description="Success message")
