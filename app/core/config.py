"""
Application configuration using Pydantic settings.

Loads configuration from environment variables.
"""

from typing import Literal
from pydantic import Field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings.

    All settings can be configured via environment variables.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: PostgresDsn = Field(
        default=None,
        description="PostgreSQL database URL",
    )
    feature_store_url: PostgresDsn = Field(
        default=None,
        description="Feature store database URL",
    )

    # BigQuery Configuration
    bigquery_query_cache_ttl: int = Field(
        default=3600, description="BigQuery query result cache TTL in seconds"
    )

    # BigQuery Optimization Configuration (for large-scale data processing)
    bigquery_max_bytes_scanned: int = Field(
        default=10_000_000_000_000,  # 10 TB
        description="Maximum bytes allowed to scan per query (fail-fast threshold)"
    )
    bigquery_target_rows_per_chunk: int = Field(
        default=100_000,
        description="Target number of rows per chunk for parallel processing"
    )
    bigquery_max_parallel_queries: int = Field(
        default=10,
        description="Maximum number of parallel queries (respects BigQuery rate limits)"
    )
    bigquery_max_chunks: int = Field(
        default=1000,
        description="Maximum number of chunks to create (prevents extreme cases, independent of concurrency)"
    )
    bigquery_batch_size: int = Field(
        default=10_000,
        description="Batch size for BigQuery inserts/loads"
    )
    bigquery_sample_size: int = Field(
        default=10_000,
        description="Number of rows to sample for initial data profiling"
    )
    bigquery_max_concurrent_inserts: int = Field(
        default=10,
        description="Maximum number of concurrent batch insert operations for parallel writes"
    )

    # BigQuery Data Validation Configuration (Pre-processing & Per-chunk)
    validation_max_date_range_days: int = Field(
        default=3650,  # 10 years
        description="Maximum allowed date range in days for queries"
    )
    validation_allow_future_dates: bool = Field(
        default=False,
        description="Allow end_date to be in the future"
    )
    validation_min_row_threshold: int = Field(
        default=100,
        description="Minimum number of rows required for processing"
    )
    validation_max_null_percentage: float = Field(
        default=0.5,  # 50%
        description="Maximum allowed NULL percentage per column (0.0-1.0)"
    )
    validation_max_duplicate_percentage: float = Field(
        default=0.1,  # 10%
        description="Maximum allowed duplicate key percentage (0.0-1.0)"
    )
    validation_constant_column_threshold: int = Field(
        default=5,
        description="Minimum unique values required (below this = constant column)"
    )
    validation_min_variance_threshold: float = Field(
        default=0.01,
        description="Minimum variance required for numeric columns"
    )
    validation_enable_per_chunk: bool = Field(
        default=True,
        description="Enable per-chunk validation during parallel processing"
    )

    # BigQuery Feature Store Configuration
    # Used when driver_set.type = "bigquery"
    feature_store_bigquery_project: str | None = Field(
        default=None, description="BigQuery project ID for feature store"
    )
    feature_store_bigquery_dataset: str = Field(
        default="feature_store", description="BigQuery dataset for feature store"
    )
    feature_store_bigquery_credentials: str | None = Field(
        default=None,
        description="Path to BigQuery feature store service account JSON",
    )

    # API
    api_host: str = Field(default="0.0.0.0", description="API host")
    api_port: int = Field(default=8000, description="API port")
    api_reload: bool = Field(default=True, description="Enable auto-reload")

    # LLM Configuration
    openai_api_key: str | None = Field(default=None, description="OpenAI API key")
    anthropic_api_key: str | None = Field(
        default=None, description="Anthropic API key"
    )
    llm_provider: Literal["openai", "anthropic"] = Field(
        default="openai", description="LLM provider to use"
    )
    llm_model: str = Field(
        default="gpt-4o-mini", description="LLM model name"
    )

    # LangGraph
    langgraph_checkpoint_path: str = Field(
        default="./checkpoints", description="Path to store checkpoints"
    )

    # Application
    environment: Literal["development", "staging", "production"] = Field(
        default="development", description="Environment"
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO", description="Log level"
    )

    # Feature Engineering
    max_features_to_select: int = Field(
        default=5, description="Maximum number of features to select"
    )
    simulation_samples: int = Field(
        default=1000, description="Number of samples for feature simulation"
    )


# Global settings instance
settings = Settings()
