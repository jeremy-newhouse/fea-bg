"""
Driver Set Pydantic schemas.

Schemas for driver set CRUD operations and validation.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class DriverSetBase(BaseModel):
    """Base schema for driver set."""

    name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique name for the driver set",
        examples=["postgres_default", "production_datawarehouse"],
    )
    connection_string: str = Field(
        ...,
        description="Full PostgreSQL connection URL including credentials",
        examples=["postgresql+asyncpg://user:pass@localhost:5432/fea_sample"],
    )
    database_name: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Target database name",
        examples=["fea_sample", "production_db"],
    )
    schema_name: str = Field(
        default="public",
        description="Database schema name",
        examples=["public", "feature_engineering"],
    )
    table_names: list[str] = Field(
        ...,
        min_length=1,
        description="List of table names required for feature engineering",
        examples=[
            ["transactions", "customers", "merchants", "products", "markets"]
        ],
    )
    description: str | None = Field(
        default=None,
        description="Human-readable description of this driver set",
        examples=["Default driver set for sample data"],
    )
    is_active: bool = Field(
        default=True, description="Whether this driver set is currently active"
    )


class DriverSetCreate(DriverSetBase):
    """Schema for creating a new driver set."""

    pass


class DriverSetUpdate(BaseModel):
    """Schema for updating an existing driver set."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    connection_string: str | None = Field(default=None)
    database_name: str | None = Field(default=None, min_length=1, max_length=100)
    schema_name: str | None = Field(default=None)
    table_names: list[str] | None = Field(default=None)
    description: str | None = Field(default=None)
    is_active: bool | None = Field(default=None)


class DriverSetRead(DriverSetBase):
    """Schema for reading a driver set."""

    id: uuid.UUID = Field(..., description="Unique identifier")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = {"from_attributes": True}


class DriverSetValidationResult(BaseModel):
    """Schema for driver set validation result."""

    valid: bool = Field(..., description="Whether the driver set is valid")
    message: str = Field(..., description="Validation message")
    connection_successful: bool = Field(
        ..., description="Whether connection was successful"
    )
    tables_found: list[str] = Field(
        default_factory=list, description="Tables found in the database"
    )
    missing_tables: list[str] = Field(
        default_factory=list, description="Tables specified but not found"
    )
