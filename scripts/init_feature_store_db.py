"""
Initialize feature store database tables.

Creates all tables in the fea_store database for the feature store.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.models.base import Base

# Import feature store models to ensure they're registered
from app.models.feature_store import (
    Feature,
    FeaturePack,
    FeaturePackReport,
)


async def init_feature_store_db():
    """Create all feature store database tables."""
    print("\n" + "=" * 60)
    print("Initializing Feature Store Database Tables")
    print("=" * 60 + "\n")

    print(f"Database URL: {settings.feature_store_url}")

    # Create engine for feature store database
    engine = create_async_engine(
        str(settings.feature_store_url),  # Convert PostgresDsn to string
        echo=True,  # Show SQL statements
    )

    try:
        # Get only feature store tables
        feature_store_tables = [
            FeaturePack.__table__,
            Feature.__table__,
            FeaturePackReport.__table__,
        ]

        async with engine.begin() as conn:
            # Drop only feature store tables (for fresh start)
            print("\nDropping existing feature store tables...")
            await conn.run_sync(
                Base.metadata.drop_all,
                tables=feature_store_tables
            )

            # Create only feature store tables
            print("\nCreating feature store tables...")
            await conn.run_sync(
                Base.metadata.create_all,
                tables=feature_store_tables
            )

        print("\n✓ All feature store tables created successfully\n")
        print("Tables created:")
        print("  - feature_packs (with data_table_name field)")
        print("  - features")
        print("  - feature_pack_reports")
        print("\nNote: Feature data tables are created dynamically per feature pack")
        print("\n" + "=" * 60 + "\n")

    except Exception as e:
        print(f"\n❌ Error initializing feature store database: {e}\n")
        raise
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(init_feature_store_db())
