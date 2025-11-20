"""
Driver Set model for database connection configuration.

A driver set defines a data source configuration including connection details
and table specifications for feature engineering workflows.
"""

import uuid
from datetime import datetime
from typing import List

from sqlalchemy import JSON, Boolean, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DriverSet(Base):
    """
    Driver Set model.

    Defines a data source configuration for feature engineering workflows,
    including connection string, database, schema, and table specifications.
    """

    __tablename__ = "driver_sets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="postgres", comment="Driver type (postgres, bigquery, etc.)"
    )
    connection_string: Mapped[str] = mapped_column(
        Text, nullable=False, comment="Full connection URL or API credentials"
    )
    database_name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="Target database name"
    )
    schema_name: Mapped[str] = mapped_column(
        String(100), nullable=False, default="public", comment="Database schema name"
    )
    table_names: Mapped[List[str]] = mapped_column(
        JSON,
        nullable=False,
        comment="List of table names to use for feature engineering",
    )
    description: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Human-readable description"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="Whether this driver set is active"
    )
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Helper properties for BigQuery field mappings
    @property
    def project_id(self) -> str | None:
        """
        For BigQuery: returns database_name as project ID.
        For PostgreSQL: returns None.

        This property makes it explicit that database_name maps to project_id
        when working with BigQuery driver sets.
        """
        return self.database_name if self.type == "bigquery" else None

    @property
    def dataset(self) -> str | None:
        """
        For BigQuery: returns schema_name as dataset.
        For PostgreSQL: returns None.

        This property makes it explicit that schema_name maps to dataset
        when working with BigQuery driver sets.
        """
        return self.schema_name if self.type == "bigquery" else None

    @property
    def credentials_path(self) -> str | None:
        """
        For BigQuery: returns connection_string as credentials path (if it's a JSON file path).
        For PostgreSQL: returns None.

        This property makes it explicit that connection_string maps to credentials path
        when working with BigQuery driver sets.
        """
        if self.type == "bigquery" and self.connection_string:
            # Return path only if it looks like a file path (ends with .json)
            return self.connection_string if self.connection_string.endswith(".json") else None
        return None

    def __repr__(self) -> str:
        return f"<DriverSet(name={self.name}, type={self.type}, database={self.database_name}, active={self.is_active})>"
