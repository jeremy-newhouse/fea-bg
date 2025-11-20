# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a AI Feature Engineering - a multi-agent AI system built with LangGraph supporting both PostgreSQL and BigQuery backends. It demonstrates automated feature selection and simulation for transaction data analysis using specialized agents orchestrated through a LangGraph workflow, with advanced BigQuery optimizations for large-scale data processing (10M-100M rows).

**Tech Stack**: Python 3.12+, FastAPI, LangGraph, LangChain, PostgreSQL 16, BigQuery, SQLAlchemy 2.0, Pydantic v2

**Key Features**:
- **Multi-Backend Support**: PostgreSQL (local development) and BigQuery (cloud production)
- **Intelligent Query Optimization**: Automatic data profiling, chunking, and parallel execution for BigQuery
- **Large-Scale Processing**: Handles 10M-100M rows via parallel chunk processing (vs 5K-10K previously)
- **Data Quality Validation**: 2-phase validation framework (pre-processing + per-chunk) with configurable thresholds
- **Cost Optimized**: 50% reduction in BigQuery costs through temp table staging + 70-90% savings on invalid data
- **Fail-Fast Validation**: Rejects queries exceeding configurable thresholds (10 TB default, max date range, etc.)

## Development Commands

### Initial Setup
```bash
# Complete setup (install dependencies, start DB, generate synthetic data)
make setup

# Or step-by-step:
poetry install           # Install dependencies
make db-up              # Start PostgreSQL with Docker
python scripts/generate_data.py  # Generate 10k+ synthetic transactions
```

### Running the Application
```bash
make run                # Start FastAPI server
# Or: python run.py
# Or: uvicorn app.main:app --reload

# API available at:
# - http://localhost:8000
# - http://localhost:8000/docs (Swagger UI)
```

### Testing
```bash
make test              # Run all tests
make test-cov          # Run with coverage report
pytest tests/test_api.py -v  # Run specific test file
```

### Code Quality
```bash
make format            # Format with Black
make lint              # Lint with Ruff
make type-check        # Type check with mypy
make pre-commit-run    # Run all pre-commit hooks
```

### Database
```bash
make db-up             # Start PostgreSQL
make db-down           # Stop PostgreSQL
make generate-data     # Regenerate synthetic data

# Alembic migrations
alembic revision --autogenerate -m "description"
alembic upgrade head
alembic downgrade -1
```

## Architecture

### Multi-Agent Pipeline
The system uses a **LangGraph workflow** with specialized agents for PostgreSQL and BigQuery backends:

**PostgreSQL Agents** (3):
1. **PostgresDataProcessorAgent** - Fetches transaction data from PostgreSQL, performs data quality checks
2. **PostgresFeatureMaterializerAgent** - Creates feature tables in PostgreSQL feature store
3. **PostgresReporterAgent** - Publishes feature pack metadata to PostgreSQL

**BigQuery Agents** (4 - with optimization):
1. **BigQueryQueryOptimizerAgent** - NEW! Profiles data, estimates costs, plans parallel chunks, fail-fast validation
2. **BigQueryDataProcessorAgent** - Executes parallel chunks, creates temp tables (optimized path) or single query (simple path)
3. **BigQueryFeatureMaterializerAgent** - Reads from temp table (optimized) or source (simple), creates feature tables
4. **BigQueryReporterAgent** - Publishes feature pack metadata to BigQuery feature store

**Shared Agents** (3):
1. **FeatureSelectorAgent** - Uses LLM (Claude/GPT) to select relevant features with importance scores and rationale
2. **FeatureSimulatorAgent** - Generates statistical distributions for selected features
3. **ValidatorAgent** - Validates feature quality and generates quality scores

**Workflow Paths**:
- **PostgreSQL**: Data Processor → Feature Selector → [Human Approval?] → Feature Simulator → Validator → Feature Materializer → Reporter
- **BigQuery (Optimized)**: Query Optimizer → [Fail-Fast Check] → Data Processor (Parallel) → Feature Selector → [Human Approval?] → Feature Simulator → Validator → Feature Materializer (Temp Table) → Reporter
- **BigQuery (Simple)**: Data Processor (Single Query) → Feature Selector → ... (same as PostgreSQL)

### State Management
- All agents communicate through a shared `WorkflowState` (Pydantic model defined in `app/schemas/feature_engineering.py`)
- Agents are **stateless** and **idempotent** - they can be re-run safely
- State is passed through the LangGraph pipeline, with each agent updating specific fields
- **Checkpoint Persistence**: Full workflow state is persisted to PostgreSQL using LangGraph's PostgresCheckpointSaver
  - Checkpoints are stored in the `checkpoints` table (auto-created by LangGraph)
  - Each workflow execution has a unique `thread_id` (format: `{market}_{timestamp}_{uuid}`)
  - Checkpoints enable workflow recovery, debugging, and auditing
  - Connection pool (psycopg) is shared across all workflow instances for efficiency
  - Checkpoint monitoring available via `/api/v1/checkpoints` endpoints

### Key Implementation Files
- `app/graph/workflow.py` - LangGraph workflow orchestration, graph construction, conditional routing, PostgreSQL checkpoint setup
- `app/agents/base.py` - Base agent class with common patterns
- `app/main.py` - FastAPI application setup
- `app/api/routers/feature_engineering.py` - Main workflow execution endpoint (generates unique thread IDs)
- `app/api/routers/checkpoints.py` - Checkpoint monitoring API (list, get status, delete, stats)
- `app/core/config.py` - Configuration via Pydantic Settings (loaded from `.env`)
- `app/core/database.py` - Async SQLAlchemy session management
- `app/models/` - SQLAlchemy ORM models (star schema: transactions as fact table, markets/customers/merchants/products as dimensions)

### Database Schema
Star schema design:
- **Fact Table**: `transactions` (10k+ records with amount, timestamp, status, fraud indicators)
- **Dimension Tables**: `markets`, `customers`, `merchants`, `products`
- **Checkpoint Table**: `checkpoints` (LangGraph auto-generated for workflow state persistence)
  - Stores serialized workflow state at each agent execution step
  - Indexed by `thread_id` for efficient lookups
  - Includes `checkpoint_ns`, `checkpoint_id`, `parent_checkpoint_id`, and serialized `checkpoint` data
  - Managed by LangGraph's PostgresSaver (auto-creates schema on first run)
- All tables use composite indexes for query optimization
- Foreign key constraints enforce referential integrity
- See `architecture/database.md` for full ERD and design details

## Configuration

Environment variables in `.env` (see `.env.example`):
- `DATABASE_URL` - PostgreSQL connection string (default: `postgresql+asyncpg://postgres:postgres@localhost:5432/fea_bq`)
  - **Note**: Used for both application data AND LangGraph checkpoints (same database)
  - Application uses asyncpg driver (`postgresql+asyncpg://`)
  - Checkpoints use psycopg driver (converted automatically from asyncpg URL to `postgresql://`)
  - Connection pool for checkpoints: min=1, max=10 with autocommit enabled
- `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` - LLM provider key (at least one required)
- `LLM_PROVIDER` - `"openai"` or `"anthropic"` (default: openai)
- `LLM_MODEL` - Model name (default: `gpt-4o-mini`)
- `LANGGRAPH_CHECKPOINT_PATH` - Deprecated (now using PostgreSQL for checkpoints)
- `API_PORT`, `API_HOST`, `ENVIRONMENT` - API config
- `LOG_LEVEL` - Logging verbosity (see Logging section below)

### BigQuery Optimization Configuration (New!)
Additional environment variables for large-scale BigQuery processing:
- `BIGQUERY_MAX_BYTES_SCANNED` - Maximum bytes to scan threshold (default: 10 TB) - fail-fast validation
- `BIGQUERY_TARGET_ROWS_PER_CHUNK` - Target rows per chunk (default: 100,000) - for parallel processing
- `BIGQUERY_MAX_PARALLEL_QUERIES` - Max concurrent queries (default: 10) - respects BigQuery rate limits
- `BIGQUERY_BATCH_SIZE` - Batch size for inserts (default: 10,000) - optimal for BigQuery
- `BIGQUERY_SAMPLE_SIZE` - Sample size for profiling (default: 10,000) - initial data analysis
- `BIGQUERY_MAX_CONCURRENT_INSERTS` - Max concurrent batch inserts (default: 10) - parallel write operations

### BigQuery Data Validation Configuration (New!)
Environment variables for data quality validation:
- `VALIDATION_MAX_DATE_RANGE_DAYS` - Maximum allowed date range in days (default: 3650 = 10 years)
- `VALIDATION_ALLOW_FUTURE_DATES` - Allow future transaction dates (default: false)
- `VALIDATION_MIN_ROW_THRESHOLD` - Minimum rows required for processing (default: 100)
- `VALIDATION_MAX_NULL_PERCENTAGE` - Maximum NULL percentage per column (default: 0.5 = 50%)
- `VALIDATION_MAX_DUPLICATE_PERCENTAGE` - Maximum duplicate key percentage (default: 0.1 = 10%)
- `VALIDATION_CONSTANT_COLUMN_THRESHOLD` - Minimum unique values required (default: 5)
- `VALIDATION_MIN_VARIANCE_THRESHOLD` - Minimum variance for numeric columns (default: 0.01)
- `VALIDATION_ENABLE_PER_CHUNK` - Enable per-chunk validation during parallel processing (default: true)

## Logging System

### Overview
The system features a comprehensive, production-ready logging system with consistent formatting across all agents and workflow components.

### Configuration

The `LOG_LEVEL` environment variable controls logging verbosity:

- **`WARNING`** (default) - Minimal output, production-ready:
  - Workflow start/completion summaries
  - Agent execution headers/footers
  - Key metrics and results
  - Errors and warnings only
  - SQLAlchemy query logging DISABLED

- **`INFO`** - Moderate detail for development:
  - All WARNING-level output
  - Progress indicators (chunk execution, batch inserts)
  - Intermediate results
  - SQLAlchemy query logging DISABLED

- **`DEBUG`** - Full verbosity for debugging:
  - All INFO-level output
  - Detailed execution traces
  - State transitions
  - SQLAlchemy query logging ENABLED (full SQL queries with parameters)

### Log Format

All logs use a consistent format with automatic timestamps:

```
[HH:MM:SS] [AgentName] Message
```

Example output from BigQuery Data Processor:
```
[08:53:45] [BigQueryDataProcessor] ============================================================
[08:53:45] [BigQueryDataProcessor] STARTING: BigQuery Data Processing | Market: MX
[08:53:45] [BigQueryDataProcessor] ============================================================
[08:53:46] [BigQueryDataProcessor] → Execution Mode: OPTIMIZED (Parallel Chunks)
[08:53:46] [BigQueryDataProcessor]   Total Chunks: 249
[08:53:47] [BigQueryDataProcessor]   Chunk 1/249 complete | chunk_0 | 1,024 rows | Status: completed
[08:53:48] [BigQueryDataProcessor]   Chunk 2/249 complete | chunk_1 | 1,024 rows | Status: completed
...
[08:54:12] [BigQueryDataProcessor] ============================================================
[08:54:12] [BigQueryDataProcessor] COMPLETE: Optimized Path Processing
[08:54:12] [BigQueryDataProcessor]   Rows Processed: 248,768
[08:54:12] [BigQueryDataProcessor]   Duration: 25.4s
[08:54:12] [BigQueryDataProcessor] ============================================================
```

### Status Symbols

All agents use consistent status indicators:
- `→` - In progress / executing
- `✓` - Success / completed
- `❌` - Error / failed
- `⚠️` - Warning / attention needed

### Number Formatting

All numeric values use thousand separators for readability:
- `10,000` not `10000`
- `248,768 rows` not `248768 rows`
- `1.2 GB` not `1200000000 bytes`

### Agent Logging Patterns

All 10 agents follow consistent logging patterns:

1. **Header Banner** - Agent start with context
2. **Progress Updates** - Real-time execution status
3. **Completion Summary** - Metrics and results
4. **Footer Banner** - Agent completion marker

### Workflow Orchestration Logs

The workflow orchestrator provides:
- **Start Banner** - Full configuration, driver set, thread ID
- **Node Execution** - Each agent with elapsed time
- **Completion Summary** - Total duration, row counts, quality scores

Example workflow output:
```
[08:53:44] ================================================================
[08:53:44] WORKFLOW EXECUTION STARTED
[08:53:44] ================================================================
[08:53:44]   Market: MX
[08:53:44]   Driver Set: bigquery_mx_prod (type: bigquery)
[08:53:44]   Date Range: 2024-01-01 to 2024-12-31
[08:53:44]   Thread ID: mx_20250119_085344_a1b2c3
[08:53:44] ----------------------------------------------------------------

[08:53:44] → Executing node: bigquery_query_optimizer (elapsed: 0.0s)
[08:53:45] → Executing node: bigquery_data_processor (elapsed: 1.2s)
[08:54:12] → Executing node: feature_selector (elapsed: 26.5s)
...
[08:54:35] ================================================================
[08:54:35] WORKFLOW EXECUTION COMPLETE
[08:54:35] ================================================================
[08:54:35]   Total Duration: 51.2s
[08:54:35]   Total Rows Processed: 248,768
[08:54:35]   Features Selected: 5
[08:54:35]   Quality Score: 0.92
[08:54:35]   Thread ID: mx_20250119_085344_a1b2c3
[08:54:35] ================================================================
```

### Debugging Tips

**Enable Verbose Logging:**
```bash
# In .env file
LOG_LEVEL=DEBUG

# Or at runtime
LOG_LEVEL=DEBUG uvicorn app.main:app --reload
```

**Monitor SQLAlchemy Queries:**
```bash
# Set DEBUG level to see all SQL queries
LOG_LEVEL=DEBUG python run.py
```

**Track Specific Agent:**
```bash
# All logs are prefixed with [AgentName]
# Use grep to filter:
python run.py 2>&1 | grep "\[BigQueryDataProcessor\]"
```

### Performance Considerations

**Why WARNING is Default:**
- Reduces log volume by 80-90% in production
- Disables expensive SQLAlchemy query logging
- Still captures all errors, warnings, and key metrics
- Maintains readability for monitoring

**When to Use DEBUG:**
- Troubleshooting workflow failures
- Analyzing query performance
- Debugging state transitions
- Understanding agent behavior

See [LOGGING.md](/Volumes/repos/fea-bq/LOGGING.md) for comprehensive logging documentation.

## BigQuery Large-Scale Optimization

### Overview
The system includes advanced optimizations for processing 10M-100M rows of BigQuery data through:
1. **Intelligent Query Optimization**: Automatic data profiling and cost estimation
2. **Parallel Chunk Processing**: Up to 10 concurrent queries with dynamic chunking
3. **Data Quality Validation**: 2-phase validation framework (pre-processing + per-chunk)
4. **Temporary Table Staging**: Eliminates duplicate queries, reduces costs by 50%
5. **Fail-Fast Validation**: Rejects queries exceeding 10 TB scan threshold
6. **Backward Compatibility**: Maintains simple path for small datasets (< 100K rows)

### Optimization Workflow (BigQuery Only)

When a BigQuery driver_set is used, the workflow automatically:

1. **Query Optimizer Agent** (`app/agents/bigquery_query_optimizer.py`):
   - Samples 10K rows using TABLESAMPLE for profiling
   - Estimates total row count and bytes to scan (dry-run API)
   - Calculates optimal chunk boundaries (dynamic by row count)
   - Fail-fast check: Rejects if > 10 TB to scan
   - Generates query templates for parallel execution

2. **Data Processor Agent** (`app/agents/bigquery_data_processor.py`):
   - **Optimized Path** (if optimization_metadata present):
     - Executes chunks in parallel (10 concurrent, semaphore-controlled)
     - Writes results to temporary BigQuery table (`temp_raw_data_{thread_id}`)
     - Temp table expires after 24 hours
     - Returns `temp_table_name` instead of `raw_transactions`
   - **Simple Path** (backward compatible):
     - Single query with LIMIT 5000
     - Returns `raw_transactions` in state

3. **Feature Materializer Agent** (`app/agents/bigquery_feature_materializer.py`):
   - **Optimized Path**: Reads from temp table (no re-query!)
   - **Simple Path**: Queries source directly (backward compatible)
   - Calculates features and writes to feature store

### Parallel Execution Utility

New utility module (`app/utils/parallel_executor.py`) provides:
- `ParallelExecutor` class with semaphore-based concurrency control
- `execute_chunks_parallel()` - Executes multiple chunks with error handling
- `execute_batch_insert()` - Batch inserts with configurable size
- Automatic rate limiting (max 10 concurrent queries)

### Performance Benefits

- **80% latency reduction** via parallel chunk execution
- **50% cost savings** by eliminating duplicate BigQuery queries
- **Memory efficient**: Temp tables instead of in-memory storage
- **Scalable**: Handles 10M-100M rows (vs 5K-10K previously)

### BigQuery Best Practices Applied

✅ Partition pruning (transaction_date filtering)
✅ Early filtering (market code before JOIN)
✅ Temporary tables (intermediate staging)
✅ Batch inserts (10K rows/batch optimal)
✅ Cost estimation (dry-run before execution)
✅ Parallel processing (respects rate limits)
✅ Explicit column lists (no SELECT *)
✅ Minimal ORDER BY usage

## Project Structure Notes

```
app/
├── agents/         # 10 agent implementations (PostgreSQL, BigQuery, shared)
│   ├── base.py                             # Base agent class
│   ├── bigquery_query_optimizer.py         # NEW! Query optimization for BigQuery
│   ├── bigquery_data_processor.py          # Parallel chunk processing
│   ├── bigquery_feature_materializer.py    # Temp table-based materialization
│   ├── bigquery_reporter.py                # BigQuery feature store publishing
│   ├── postgres_data_processor.py          # PostgreSQL data fetching
│   ├── postgres_feature_materializer.py    # PostgreSQL materialization
│   ├── postgres_reporter.py                # PostgreSQL publishing
│   ├── feature_selector.py                 # LLM-based feature selection (shared)
│   ├── feature_simulator.py                # Statistical simulation (shared)
│   └── validator.py                        # Quality validation (shared)
├── api/routers/    # FastAPI route handlers
├── core/           # Config, database, BigQuery client, dependency injection
├── graph/          # LangGraph workflow (workflow.py is the orchestrator)
├── models/         # SQLAlchemy ORM models (async, Pydantic v2)
├── schemas/        # Pydantic schemas (WorkflowState, OptimizationMetadata, ChunkMetadata)
├── utils/          # NEW! Utility modules
│   └── parallel_executor.py                # Parallel BigQuery execution
└── main.py         # FastAPI app entry point

architecture/       # Comprehensive architecture docs (start with overview.md)
scripts/            # Data generation and utilities
tests/              # pytest tests (conftest.py has fixtures)
alembic/            # Database migrations
feature_packs/      # Generated markdown files (output from Reporter agent)
```

## Important Patterns

### Async/Await Throughout
All database operations and agents use `async/await`. Database sessions are async (`AsyncSession` from SQLAlchemy 2.0).

### Agent Implementation Pattern
All agents in `app/agents/` follow this pattern:
```python
class SomeAgent(BaseAgent):
    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        # 1. Extract needed data from state
        # 2. Perform agent-specific logic
        # 3. Return dict with state updates (merged by LangGraph)
        # 4. Always set "current_agent" field
        # 5. Add any errors to "errors" list
```

### LLM Integration
- LLM is initialized in `workflow.py:_initialize_llm()` based on `LLM_PROVIDER` env var
- Feature Selector agent is the primary LLM consumer (uses structured prompting for feature selection)
- Temperature set to 0.7 for balanced creativity/consistency

### Conditional Routing
The workflow uses conditional edges (see `workflow.py:110-117`):
- After Feature Selector, check if `human_approval_required` is true
- Route to human approval node or directly to simulator

### Error Handling
Agents add errors to `state.errors` list rather than raising exceptions. This allows the workflow to continue and collect all issues.

## Testing Notes

- Uses pytest with async support (`pytest-asyncio`)
- `tests/conftest.py` provides database fixtures and test client
- Tests use in-memory SQLite for speed
- Run specific tests: `pytest tests/test_api.py::test_health_check -v`

## Production Features

This implementation includes production-ready features:
- ✅ **PostgreSQL Checkpoint Persistence** - Full workflow state persisted to database at each step
- ✅ **Unique Thread IDs** - Each workflow execution tracked with unique identifier (market_timestamp_uuid)
- ✅ **Checkpoint Monitoring API** - List, inspect, and delete checkpoints via REST API
- ✅ **Connection Pooling** - Shared psycopg connection pool for checkpoint operations (min=1, max=10)
- ✅ **Thread ID in Reports** - All reports include thread_id for traceability
- ✅ **Multi-Backend Support** - Full PostgreSQL and BigQuery support with conditional agent routing

### Checkpoint API Endpoints
- `GET /api/v1/checkpoints/` - List all workflow checkpoints
- `GET /api/v1/checkpoints/{thread_id}` - Get checkpoint details for specific workflow
- `DELETE /api/v1/checkpoints/{thread_id}` - Delete all checkpoints for a thread
- `GET /api/v1/checkpoints/stats/summary` - Get checkpoint storage statistics

## POC Limitations

This is a proof-of-concept with intentional limitations:
- No authentication/authorization
- Human approval is auto-approved (see `workflow.py:_human_approval_node`)
- No workflow resume functionality (checkpoints are for monitoring/auditing only)
- Single LLM provider per run
- Basic error handling

## Architecture Documentation

Comprehensive architecture docs in `architecture/` directory:
- `overview.md` - Project goals, stakeholders, timeline
- `agents.md` - Detailed agent workflow and responsibilities (includes mermaid diagrams)
- `system-architecture.md` - High-level design
- `database.md` - Schema, ERD, design decisions
- `data-flow.md` - Data flow through the pipeline

Start with `architecture/overview.md` for project context.

## Common Development Scenarios

### Adding a New Agent
1. Create new agent file in `app/agents/` extending `BaseAgent`
2. Implement `async def execute(state: WorkflowState) -> dict[str, Any]`
3. Add node to workflow graph in `workflow.py:_build_graph()`
4. Define edges to/from the new agent
5. Update `WorkflowState` schema if new state fields needed

### Modifying LLM Prompts
Feature selection prompting logic is in `app/agents/feature_selector.py`. Prompts use LangChain's message format with system and human messages.

### Database Schema Changes
1. Modify models in `app/models/`
2. Generate migration: `alembic revision --autogenerate -m "description"`
3. Review generated migration in `alembic/versions/`
4. Apply: `alembic upgrade head`
5. Update `scripts/generate_data.py` if synthetic data generation affected

### Running Single Test
```bash
pytest tests/test_api.py::test_feature_engineering_endpoint -v -s
```

### Debugging Workflow Execution
The workflow provides comprehensive logging with timestamps and status symbols. Look for:
- `[HH:MM:SS] [AgentName] ====...====` - Agent start/completion banners
- `[HH:MM:SS] → Executing node: {name}` - Node execution with elapsed time
- `[HH:MM:SS] [AgentName] → {action}` - In-progress operations
- `[HH:MM:SS] [AgentName] ✓ {result}` - Successful completions
- `[HH:MM:SS] [AgentName] ❌ {error}` - Errors and failures
- `[HH:MM:SS] [AgentName] ⚠️ {warning}` - Warnings

Enable verbose logging with `LOG_LEVEL=DEBUG` in `.env` to see:
- Full SQLAlchemy queries with parameters
- Detailed state transitions
- All intermediate results

You can also query checkpoints via API:
```bash
# List all checkpoints
curl http://localhost:8000/api/v1/checkpoints/

# Get specific workflow status
curl http://localhost:8000/api/v1/checkpoints/US_20250118_120000_a1b2c3d4

# Get checkpoint statistics
curl http://localhost:8000/api/v1/checkpoints/stats/summary
```
