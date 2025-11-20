# Architecture Changelog

All notable changes to the AI Feature Engineering architecture will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned
- Redis caching layer for LLM responses
- Kubernetes deployment manifests
- CI/CD pipeline implementation
- BigQuery integration for pilot
- Enhanced monitoring and alerting
- Workflow resume functionality from checkpoints

## [1.1.0] - 2025-11-18

### Added
- **PostgreSQL Checkpoint Persistence**: Full workflow state persistence using LangGraph's native PostgreSQL backend
  - AsyncPostgresSaver for async checkpoint operations
  - psycopg3 async driver with connection pooling
  - Auto-created `checkpoints` table (managed by LangGraph)
  - Checkpoint metadata: thread_id, checkpoint_id, parent_checkpoint_id, serialized state
  - 5-7 checkpoints per workflow execution (~5-15 KB each)
- **Unique Thread ID Generation**: Each workflow execution tracked with unique identifier
  - Format: `{market}_{timestamp}_{uuid}` (e.g., `US_20251118_191509_bbf1b116`)
  - Included in all workflow responses via `thread_id` field
  - Enables traceability and debugging
- **Checkpoint Monitoring API**: Four new REST endpoints for checkpoint management
  - `GET /api/v1/checkpoints/` - List all workflow execution checkpoints
  - `GET /api/v1/checkpoints/{thread_id}` - Get specific checkpoint details
  - `DELETE /api/v1/checkpoints/{thread_id}` - Delete checkpoint thread
  - `GET /api/v1/checkpoints/stats/summary` - Storage statistics and pool status
- **Improved Error Handling**: Better validation and error recovery
  - FeatureSimulator: Robust handling of None/null values from LLM
  - Reporter: Fixed division by zero in histogram generation
  - Async pool initialization with proper `await pool.open()` pattern

### Changed
- **Workflow Compilation**: Now async (`await workflow.compile()`)
- **LangGraph Imports**: Migrated from sync to async checkpoint savers
  - `langgraph.checkpoint.postgres.PostgresSaver` → `langgraph.checkpoint.postgres.aio.AsyncPostgresSaver`
  - `psycopg_pool.ConnectionPool` → `psycopg_pool.AsyncConnectionPool`
- **Database Drivers**: Now using two PostgreSQL drivers
  - **asyncpg** (via SQLAlchemy): Application data tables
  - **psycopg3** (via LangGraph): Checkpoint persistence
  - Both connect to same database (`fea_bq`)
- **WorkflowState Schema**: Added `thread_id` field for tracking
- **FeatureEngineeringReport Schema**: Added `thread_id` field in response

### Technical Details

**New Dependencies**:
```toml
langgraph-checkpoint-postgres = "^2.0.0"
psycopg = {extras = ["binary", "pool"], version = "^3.1.0"}
```

**Checkpoint Table Schema** (auto-created):
```sql
CREATE TABLE checkpoints (
    thread_id TEXT,
    checkpoint_ns TEXT,
    checkpoint_id TEXT,
    parent_checkpoint_id TEXT,
    checkpoint BYTEA,              -- Serialized workflow state
    metadata JSONB,                -- Step metadata
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
```

**Connection Pool Configuration**:
```python
pool = AsyncConnectionPool(
    conninfo="postgresql://user:pass@localhost:5432/fea_bq",
    min_size=1,
    max_size=10,
    kwargs={"autocommit": True, "prepare_threshold": 0},
    open=False  # Prevent deprecated auto-open
)
await pool.open()
```

**State Persistence Flow**:
1. Workflow starts with unique `thread_id`
2. After each agent execution → checkpoint saved
3. State includes: request, data_summary, selected_features, simulated_features, validation, report
4. Checkpoints queryable via REST API
5. Manual cleanup via DELETE endpoint

**Performance Impact**:
- Checkpoint save: ~50-100ms per step (minimal overhead)
- Total workflow time: ~12-15 seconds (unchanged)
- Storage: ~5-15 KB per checkpoint, ~35-100 KB per workflow
- Database size: 104 KB after 4 workflows (28 checkpoints)

### Fixed
- Division by zero in Reporter histogram generation when all sample values identical
- None/null value handling in FeatureSimulator for LLM responses
- AsyncConnectionPool deprecation warning (now using proper async initialization)
- NotImplementedError when using sync PostgresSaver with async workflow

### Documentation Updates
- **technology-stack.md**: Added sections for LangGraph checkpoint postgres and psycopg3
- **database.md**: Added checkpoints table schema and lifecycle documentation
- **api.md**: Added checkpoint management endpoints documentation
- **CLAUDE.md**: Updated with checkpoint persistence details and API examples

### Migration Notes

**Upgrading from 1.0.0**:
1. Install new dependencies: `pip install -r requirements.txt`
2. No database migrations needed (checkpoints table auto-created)
3. Existing workflows unaffected (backward compatible)
4. New checkpoint monitoring available immediately

**Database Changes**:
- New table: `checkpoints` (auto-created by LangGraph on first run)
- No changes to existing tables (markets, customers, merchants, products, transactions)
- Same database used for both application data and checkpoints

## [1.0.0] - 2025-11-18

### Added
- **Architecture Documentation Suite**: Comprehensive architecture documentation following company meta-standards
  - `architecture/README.md` - Architecture documentation overview and navigation
  - `architecture/overview.md` - Project summary, goals, stakeholders, timeline
  - `architecture/system-architecture.md` - High-level system design with diagrams
  - `architecture/agents.md` - Multi-agent workflow and agent responsibilities
  - `architecture/technology-stack.md` - Technology choices and rationale
  - `architecture/database.md` - Database schema, ERD, design decisions
  - `architecture/api.md` - REST API endpoints and design patterns
  - `architecture/data-flow.md` - Data flow through agent pipeline
  - `architecture/deployment.md` - Deployment environments and procedures
- **Feature Pack Generation**: Reporter agent generates comprehensive markdown documentation
  - Industry-standard format following Databricks/Hopsworks best practices
  - Executive summary, feature catalog, statistical profiles
  - Data lineage, quality metrics, usage guidelines
  - Governance information and versioning
- **LangGraph Multi-Agent Workflow**: Complete orchestration system
  - 5 specialized agents (Data Processor, Feature Selector, Feature Simulator, Validator, Reporter)
  - StateGraph with conditional routing
  - Human-in-the-loop approval node
  - State management with Pydantic models
- **Database Schema**: Star schema for transaction data
  - Dimension tables: markets, customers, merchants, products
  - Fact table: transactions with foreign keys
  - SQLAlchemy 2.0 async models
  - Alembic migration support
- **FastAPI REST API**: Production-ready API implementation
  - `/feature-engineering` endpoint for workflow execution
  - `/database/stats` and `/database/markets` utility endpoints
  - Automatic OpenAPI documentation
  - CORS middleware configuration
  - Dependency injection for database sessions
- **Synthetic Data Generation**: Realistic test data
  - 10,000+ transactions across 3 markets
  - 2,000 customers, 500 merchants, 100 products
  - Faker library for realistic data
  - Configurable date ranges and amounts
- **Development Environment**: Complete local setup
  - Docker Compose for PostgreSQL
  - Python virtual environment
  - Environment variable configuration
  - Setup scripts and Makefile

### Technical Details

**Core Technologies**:
- Python 3.12+ (modern type hints, async/await)
- FastAPI 0.115+ (REST API framework)
- LangGraph 0.2+ (multi-agent orchestration)
- SQLAlchemy 2.0+ (async ORM)
- PostgreSQL 16+ (database)
- Pydantic 2.0+ (data validation)
- LangChain (LLM abstraction)

**AI/ML Stack**:
- Anthropic Claude (primary LLM)
- OpenAI GPT (alternative LLM)
- Feature selection via LLM prompting
- Statistical simulation with NumPy

**Architecture Patterns**:
- Multi-agent pipeline architecture
- State machine workflow (LangGraph)
- Dependency injection (FastAPI)
- Repository pattern (database access)
- Factory pattern (workflow creation)

**Database Design**:
- Star schema (dimension + fact tables)
- 3NF normalization
- Composite indexes for query optimization
- Foreign key constraints
- Timestamp mixin for audit trail

### Documentation Structure

```
architecture/
├── README.md                      # Overview and navigation
├── overview.md                    # Project summary and goals
├── system-architecture.md         # System design and diagrams
├── agents.md                      # Multi-agent architecture
├── technology-stack.md            # Tech stack and rationale
├── database.md                    # Database schema and design
├── api.md                         # API endpoints and patterns
├── data-flow.md                   # Data flow diagrams
└── deployment.md                  # Deployment and environments
```

### Compliance

This architecture complies with the following organizational standards:

- [Architecture Definition Standard](https://github.com/your-org/standards/blob/main/meta/architecture-definition.md)
- [Documentation Standard](https://github.com/your-org/standards/blob/main/meta/documentation-standard.md)
- [Backend Python Standards](https://github.com/your-org/standards/blob/main/backend/python.md)
- [Backend Tech Stack](https://github.com/your-org/standards/blob/main/backend/tech-stack.md)
- [Database Naming Conventions](https://github.com/your-org/standards/blob/main/database/naming-conventions.md)
- [Architecture Patterns](https://github.com/your-org/standards/blob/main/architecture/README.md)

### Migration Notes

**For Pilot Development**:
- Review `architecture/overview.md` for project goals and scope
- Study `architecture/agents.md` for agent workflow understanding
- Check `architecture/deployment.md` for production deployment strategy
- See `architecture/system-architecture.md` for scalability enhancements

**For New Developers**:
- Start with `architecture/README.md` for navigation
- Read `architecture/overview.md` for project context
- Review `architecture/system-architecture.md` for high-level design
- Study `architecture/agents.md` for agent implementation details

### Known Limitations (POC)

- **State Persistence**: Checkpointing disabled for POC simplicity
- **Authentication**: No authentication or authorization implemented
- **Rate Limiting**: No rate limiting on API endpoints
- **Caching**: No LLM response caching (Redis)
- **Monitoring**: Console logging only, no APM
- **Scalability**: Single instance, not horizontally scalable
- **Data Source**: PostgreSQL with synthetic data (not BigQuery)
- **Feature Store**: Markdown files only (not integrated with Databricks/Hopsworks)

### Performance Characteristics (POC)

- **End-to-End Latency**: 15-25 seconds (10k transactions)
- **LLM API Calls**: 5-15 seconds (dominates pipeline)
- **Database Queries**: 1-3 seconds
- **Feature Generation**: 0.5-1 second
- **Memory Usage**: ~200-400 MB per workflow

### Breaking Changes

N/A - Initial release

### Deprecations

N/A - Initial release

---

## Version History Summary

| Version | Date | Type | Key Changes |
|---------|------|------|-------------|
| 1.0.0 | 2025-11-18 | Initial | Complete architecture documentation and POC implementation |

---

## Future Releases

### [2.0.0] - Planned Q1 2026 (Production Pilot)

**Breaking Changes**:
- BigQuery data source (migration from PostgreSQL)
- Authentication required for all endpoints
- API version prefix `/v1/` added

**Additions**:
- Redis caching layer
- Feature store integration (Databricks or Hopsworks)
- Kubernetes deployment
- CI/CD pipeline
- Enhanced monitoring (Prometheus, Grafana)
- Rate limiting
- Horizontal scaling support

**Infrastructure**:
- Cloud deployment (AWS/GCP/Azure)
- Managed database (Cloud SQL)
- Load balancing
- Auto-scaling
- Backup and disaster recovery

---

*This architecture documentation follows the [Architecture Definition Standard](https://github.com/your-org/standards/blob/main/meta/architecture-definition.md)*
*For questions or updates, contact the Architecture team*
