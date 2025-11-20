"""
Feature Store Models.

SQLAlchemy models for feature store tables in the fea_store database.
"""

import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class FeaturePack(Base):
    """
    Feature Pack model.

    Represents a versioned collection of features for a specific market and time period.
    """

    __tablename__ = "feature_packs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(
        String(200), nullable=False, comment="Feature pack name"
    )
    version: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="Semantic version (e.g., 1.0.0)"
    )
    description: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Feature pack description"
    )
    market: Mapped[str] = mapped_column(
        String(10), nullable=False, index=True, comment="Market code (e.g., US, MX)"
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="draft",
        index=True,
        comment="Status: draft, published, deprecated, archived",
    )

    # Lineage - traceability to source data
    driver_set_name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Driver set used to generate features"
    )
    start_date: Mapped[datetime] = mapped_column(
        nullable=False, comment="Start date of data range"
    )
    end_date: Mapped[datetime] = mapped_column(
        nullable=False, comment="End date of data range"
    )
    thread_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        index=True,
        comment="LangGraph workflow thread ID",
    )

    # Workflow metadata
    workflow_execution_time: Mapped[float | None] = mapped_column(
        Numeric(10, 2),
        nullable=True,
        comment="Workflow execution time in seconds",
    )

    # Snapshot metadata
    snapshot_taken_at: Mapped[datetime | None] = mapped_column(
        nullable=True, comment="When the actual data snapshot was taken"
    )
    snapshot_row_count: Mapped[int | None] = mapped_column(
        Integer, nullable=True, comment="Number of rows in the snapshot"
    )
    extraction_queries: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="SQL queries used to extract actual data",
    )
    feature_columns: Mapped[list | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Ordered list of feature column names",
    )
    data_table_name: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
        comment="Name of the table containing materialized feature data",
    )

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, onupdate=datetime.utcnow
    )
    published_at: Mapped[datetime | None] = mapped_column(
        nullable=True, comment="When the feature pack was published"
    )

    # Relationships
    features: Mapped[List["Feature"]] = relationship(
        "Feature", back_populates="feature_pack", cascade="all, delete-orphan"
    )
    reports: Mapped[List["FeaturePackReport"]] = relationship(
        "FeaturePackReport", back_populates="feature_pack", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("name", "version", name="uq_feature_pack_name_version"),
        Index("idx_feature_packs_market", "market"),
        Index("idx_feature_packs_status", "status"),
        Index("idx_feature_packs_thread_id", "thread_id"),
    )

    def __repr__(self) -> str:
        return f"<FeaturePack(name='{self.name}', version='{self.version}', market='{self.market}')>"


class Feature(Base):
    """
    Feature model.

    Represents an individual feature within a feature pack.
    """

    __tablename__ = "features"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    feature_pack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feature_packs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Feature definition
    name: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True, comment="Feature name"
    )
    feature_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="Feature type: numerical, categorical, boolean",
    )
    importance_score: Mapped[float | None] = mapped_column(
        Numeric(5, 4), nullable=True, comment="Feature importance score (0-1)"
    )
    rationale: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Rationale for feature selection"
    )

    # Feature schema
    data_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True, comment="Data type: int, float, string, boolean"
    )
    nullable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="Whether feature can be null"
    )

    # Statistics from simulator
    stats: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
        comment="Feature statistics: mean, std, min, max, percentiles, distribution",
    )

    # Validation results
    validation_score: Mapped[float | None] = mapped_column(
        Numeric(5, 4), nullable=True, comment="Feature validation score (0-1)"
    )
    quality_issues: Mapped[list | None] = mapped_column(
        JSONB, nullable=True, comment="Array of quality issues"
    )

    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    feature_pack: Mapped["FeaturePack"] = relationship(
        "FeaturePack", back_populates="features"
    )

    __table_args__ = (
        Index("idx_features_pack_id", "feature_pack_id"),
        Index("idx_features_name", "name"),
    )

    def __repr__(self) -> str:
        return f"<Feature(name='{self.name}', type='{self.feature_type}')>"


class FeaturePackReport(Base):
    """
    Feature Pack Report model.

    Stores markdown reports generated for feature packs.
    """

    __tablename__ = "feature_pack_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    feature_pack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feature_packs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    report_content: Mapped[str] = mapped_column(
        Text, nullable=False, comment="Full markdown report content"
    )
    report_format: Mapped[str] = mapped_column(
        String(20), nullable=False, default="markdown", comment="Report format"
    )

    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    # Relationships
    feature_pack: Mapped["FeaturePack"] = relationship(
        "FeaturePack", back_populates="reports"
    )

    __table_args__ = (Index("idx_reports_pack_id", "feature_pack_id"),)

    def __repr__(self) -> str:
        return f"<FeaturePackReport(pack_id='{self.feature_pack_id}')>"
