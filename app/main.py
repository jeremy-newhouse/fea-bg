"""
FastAPI application entry point.

Main application configuration and setup.
"""

from app.core.bigquery_client import BigQueryClientManager
from app.core.feature_store_connection import FeatureStoreConnectionManager
from app.core.config import settings
from app.api.routers import feature_engineering, database, checkpoints, driver_sets, feature_store
from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Handles startup and shutdown events.
    """
    # Startup
    print("\n" + "=" * 60)
    print("AI Feature Engineering - Starting Up")
    print("=" * 60)
    print(f"Environment: {settings.environment}")
    print(f"LLM Provider: {settings.llm_provider}")
    print(f"Database: {str(settings.database_url)}")
    print(f"Feature Store: {str(settings.feature_store_url)}")
    print("=" * 60 + "\n")

    # Initialize feature store connection pool
    FeatureStoreConnectionManager.initialize()
    print("✓ Feature store connection pool initialized\n")

    # Initialize BigQuery feature store dataset (if configured)
    if settings.feature_store_bigquery_project and settings.feature_store_bigquery_dataset:
        try:
            print(
                f"Checking BigQuery feature store dataset: {settings.feature_store_bigquery_project}.{settings.feature_store_bigquery_dataset}")

            # Create BigQuery client for feature store
            fs_client = BigQueryClientManager(
                project_id=settings.feature_store_bigquery_project,
                dataset=settings.feature_store_bigquery_dataset,
                credentials_path=settings.feature_store_bigquery_credentials,
            )

            # Ensure dataset exists
            fs_client.create_dataset_if_not_exists()
            print(
                f"✓ BigQuery feature store dataset ready: {settings.feature_store_bigquery_project}.{settings.feature_store_bigquery_dataset}\n")

        except Exception as e:
            print(
                f"⚠️  Warning: Could not initialize BigQuery feature store dataset: {e}")
            print(
                "   Workflows using BigQuery feature store may fail. Continuing startup...\n")

    yield

    # Shutdown
    print("\n" + "=" * 60)
    print("AI Feature Engineering - Shutting Down")
    print("=" * 60)

    # Cleanup feature store connections
    await FeatureStoreConnectionManager.dispose()
    print("✓ Feature store connections disposed")
    print("=" * 60 + "\n")


# Create FastAPI app
app = FastAPI(
    title="AI Feature Engineering",
    description=(
        "Multi-agent AI system for feature engineering using LangGraph. "
        "Performs feature selection and simulation on transaction data."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(feature_engineering.router)
app.include_router(database.router)
app.include_router(checkpoints.router)
app.include_router(driver_sets.router)
app.include_router(feature_store.router)


@app.get("/", tags=["root"])
async def root() -> dict[str, str]:
    """
    Root endpoint.

    Returns:
        Welcome message
    """
    return {
        "message": "AI Feature Engineering API",
        "version": "0.1.0",
        "docs": "/docs",
    }


@app.get("/health", tags=["root"])
async def health() -> dict[str, str]:
    """
    Health check endpoint.

    Returns:
        Health status
    """
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_level=settings.log_level.lower(),
    )
