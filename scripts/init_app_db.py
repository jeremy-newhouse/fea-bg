"""
Initialize app database tables.

Creates all tables in the fea_bq database including driver_sets and checkpoints.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.core.database import engine
from app.models.base import Base


async def init_db():
    """Create all database tables."""
    print("\n" + "=" * 60)
    print("Initializing App Database Tables")
    print("=" * 60 + "\n")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    print("✓ All tables created successfully\n")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    asyncio.run(init_db())
