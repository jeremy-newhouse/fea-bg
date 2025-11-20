"""
Pydantic schemas for feature engineering workflow.

Defines request/response models and workflow state.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class FeatureEngineeringRequest(BaseModel):
    """Request model for feature engineering endpoint."""

    driver_set_name: str = Field(
        ..., description="Name of the driver set to use for data source"
    )
    market: str = Field(..., description="Market code (e.g., US, MX, CA)")
    start_date: datetime = Field(..., description="Start date for analysis")
    end_date: datetime = Field(..., description="End date for analysis")
    max_features: int = Field(default=5, description="Maximum features to select")


class TransactionData(BaseModel):
    """Processed transaction data summary."""

    total_transactions: int
    total_amount: Decimal
    unique_customers: int
    unique_merchants: int
    unique_products: int
    date_range: tuple[datetime, datetime]


class SelectedFeature(BaseModel):
    """A selected feature with metadata."""

    name: str
    feature_type: str
    description: str
    importance_score: float
    selection_reason: str


class SimulatedFeature(BaseModel):
    """Simulated feature with distribution data."""

    name: str
    mean_value: float
    std_dev: float
    min_value: float
    max_value: float
    sample_values: list[float]


class ValidationResult(BaseModel):
    """Validation result for feature engineering."""

    is_valid: bool
    quality_score: float
    issues: list[str]
    warnings: list[str]


class ChunkValidationResult(BaseModel):
    """Validation metrics for a single data chunk."""

    chunk_id: str = Field(..., description="Chunk identifier")
    total_rows: int = Field(..., description="Total rows in chunk")
    unique_ids: int = Field(..., description="Unique transaction IDs (duplicate detection)")
    null_counts: dict[str, int] = Field(default_factory=dict, description="NULL counts per column")
    null_percentages: dict[str, float] = Field(default_factory=dict, description="NULL percentages per column")
    negative_amount_count: int = Field(default=0, description="Count of negative amounts")
    future_date_count: int = Field(default=0, description="Count of future dates")
    unique_value_counts: dict[str, int] = Field(default_factory=dict, description="Unique value counts per column (constant column detection)")
    variance_stats: dict[str, float] = Field(default_factory=dict, description="Variance stats for numeric columns")
    validation_passed: bool = Field(..., description="Whether chunk passed all validations")
    validation_errors: list[str] = Field(default_factory=list, description="List of validation errors")
    validation_warnings: list[str] = Field(default_factory=list, description="List of validation warnings")


class ChunkMetadata(BaseModel):
    """Metadata for a single data chunk in parallel processing."""

    chunk_id: str = Field(..., description="Unique identifier for this chunk")
    start_date: datetime = Field(..., description="Start date for this chunk")
    end_date: datetime = Field(..., description="End date for this chunk")
    estimated_rows: int = Field(..., description="Estimated number of rows in chunk")
    actual_rows: int | None = Field(None, description="Actual rows processed (set after execution)")
    query_template: str = Field(..., description="SQL query template for this chunk")
    status: str = Field(default="pending", description="Processing status: pending, processing, completed, failed")
    error: str | None = Field(None, description="Error message if chunk processing failed")
    validation_result: ChunkValidationResult | None = Field(None, description="Per-chunk validation results (Phase 2)")


class OptimizationMetadata(BaseModel):
    """Metadata from query optimization and data profiling."""

    sample_size: int = Field(..., description="Number of rows sampled for profiling")
    total_rows_estimate: int = Field(..., description="Estimated total rows in dataset")
    bytes_to_scan: int = Field(..., description="Estimated bytes to scan (from dry-run)")
    date_range: tuple[datetime, datetime] = Field(..., description="Actual date range in data")
    cardinality_stats: dict[str, int] = Field(
        ..., description="Cardinality of key columns (e.g., unique customers, merchants)"
    )
    chunks: list[ChunkMetadata] = Field(
        default_factory=list, description="List of chunk metadata for parallel processing"
    )
    optimization_strategy: str = Field(
        ..., description="Strategy used: 'single_query', 'monthly_chunks', 'weekly_chunks', 'dynamic_chunks'"
    )
    should_proceed: bool = Field(
        ..., description="Whether to proceed with processing (false = fail-fast)"
    )
    fail_reason: str | None = Field(
        None, description="Reason for failure if should_proceed is false"
    )


class FeatureEngineeringReport(BaseModel):
    """Final report from feature engineering workflow."""

    thread_id: str = Field(..., description="Unique workflow execution thread ID")
    request: FeatureEngineeringRequest
    data_summary: TransactionData
    selected_features: list[SelectedFeature]
    simulated_features: list[SimulatedFeature]
    validation: ValidationResult
    execution_time_seconds: float
    metadata: dict[str, Any]


class WorkflowState(BaseModel):
    """
    State object for the LangGraph workflow.

    This is passed between agents and maintains the entire workflow state.
    """

    # Input
    request: FeatureEngineeringRequest
    thread_id: str | None = None

    # Query optimization metadata (added for large-scale processing)
    optimization_metadata: OptimizationMetadata | None = None
    temp_table_name: str | None = Field(
        None, description="Name of temporary table storing raw data (replaces raw_transactions)"
    )

    # Agent outputs
    data_summary: TransactionData | None = None
    raw_transactions: list[dict[str, Any]] | None = Field(
        None,
        description="Raw transaction data (deprecated for large datasets, use temp_table_name instead)"
    )
    selected_features: list[SelectedFeature] | None = None
    simulated_features: list[SimulatedFeature] | None = None
    validation: ValidationResult | None = None
    report: FeatureEngineeringReport | None = None

    # Feature materialization (table name and metadata)
    data_table_name: str | None = None
    feature_columns: list[str] | None = None
    extraction_queries: dict[str, Any] | None = None
    snapshot_taken_at: datetime | None = None
    snapshot_row_count: int | None = None

    # Workflow metadata
    current_agent: str | None = None
    errors: list[str] = Field(default_factory=list)
    start_time: datetime = Field(default_factory=datetime.now)
    human_approval_required: bool = False
    human_approved: bool = False

    class Config:
        arbitrary_types_allowed = True
