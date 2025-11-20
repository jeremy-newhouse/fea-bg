"""
Setup driver sets with types.

This script:
1. Updates the postgres_default driver set to have type='postgres'
2. Creates a new bigquery_default driver set
"""

import asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.driver_set import DriverSet


async def setup_driver_sets():
    """Setup driver sets with types."""
    async for db in get_db():
        # Check if postgres_default exists
        result = await db.execute(
            select(DriverSet).where(DriverSet.name == "postgres_default")
        )
        postgres_driver = result.scalar_one_or_none()

        if postgres_driver:
            # Update type if not set
            if not postgres_driver.type or postgres_driver.type != "postgres":
                postgres_driver.type = "postgres"
                print(f"✓ Updated postgres_default driver set type to 'postgres'")
            else:
                print(f"✓ postgres_default driver set already has type='postgres'")
        else:
            print("⚠ postgres_default driver set not found")

        # Check if bigquery_default exists
        result = await db.execute(
            select(DriverSet).where(DriverSet.name == "bigquery_default")
        )
        bq_driver = result.scalar_one_or_none()

        if bq_driver:
            print(f"✓ bigquery_default driver set already exists")
        else:
            # Create bigquery_default driver set
            bq_driver = DriverSet(
                name="bigquery_default",
                type="bigquery",
                connection_string="AIzaSyADrWsFTV-_cI3dDLX7z0WMvG1HlBEgUFA",
                database_name="fea-bq-project",
                schema_name="public",
                table_names=[
                    "markets",
                    "customers",
                    "merchants",
                    "products",
                    "transactions",
                ],
                description="Default BigQuery driver set using GCP API Key",
                is_active=True,
            )
            db.add(bq_driver)
            print(f"✓ Created bigquery_default driver set")

        await db.commit()
        print("\n✅ Driver sets setup complete!")


if __name__ == "__main__":
    asyncio.run(setup_driver_sets())
