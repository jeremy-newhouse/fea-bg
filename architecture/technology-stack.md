# Technology Stack

**Version**: 1.1.0
**Last Updated**: 2025-11-19
**Status**: Active
**Related Standards**: [Backend Tech Stack](https://github.com/your-org/standards/blob/main/backend/tech-stack.md)

## Purpose

This document describes all technologies used in the AI Feature Engineering, including rationale for technology choices and version specifications.

## Technology Overview

```mermaid
graph TB
    subgraph "Runtime"
        Python[Python 3.12+]
    end

    subgraph "Web Framework"
        FastAPI[FastAPI 0.115+]
        Uvicorn[Uvicorn]
        Pydantic[Pydantic 2.0+]
    end

    subgraph "AI/ML Stack"
        LangGraph[LangGraph 0.2+]
        LangChain[LangChain]
        Anthropic[Anthropic SDK]
        OpenAI[OpenAI SDK]
    end

    subgraph "Database"
        PostgreSQL[PostgreSQL 16+]
        BigQuery[BigQuery]
        SQLAlchemy[SQLAlchemy 2.0+]
        Asyncpg[asyncpg]
        BQClient[google-cloud-bigquery]
        Psycopg[psycopg3 async]
        Alembic[Alembic]
    end

    subgraph "State Management"
        LGCheckpoint[langgraph-checkpoint-postgres]
    end

    subgraph "Data Processing"
        NumPy[NumPy]
        Faker[Faker]
    end

    subgraph "Development Tools"
        Black[Black Formatter]
        Pytest[Pytest]
        MyPy[MyPy]
    end

    Python --> FastAPI
    Python --> LangGraph
    Python --> SQLAlchemy
    Python --> NumPy

    FastAPI --> Uvicorn
    FastAPI --> Pydantic

    LangGraph --> LangChain
    LangChain --> Anthropic
    LangChain --> OpenAI

    SQLAlchemy --> Asyncpg
    SQLAlchemy --> Alembic
    Asyncpg --> PostgreSQL
    BQClient --> BigQuery

    LangGraph --> LGCheckpoint
    LGCheckpoint --> Psycopg
    Psycopg --> PostgreSQL
```

## Core Technologies

### Python 3.12+

**Role**: Primary programming language
**Version**: 3.12 or higher
**Rationale**:
- Modern type hints (PEP 695, 696)
- Improved async/await performance
- Better error messages
- Latest language features

**Key Features Used**:
- Type hints (`list[str]`, `dict[str, Any]`)
- Async/await for all I/O operations
- Context managers (`async with`)
- Dataclasses and Pydantic models
- Pattern matching (future enhancement)

**Installation**:
```bash
# macOS
brew install python@3.12

# Ubuntu/Debian
sudo apt install python3.12

# Verify
python --version  # Should be 3.12+
```

---

### FastAPI 0.115+

**Role**: Web framework for REST API
**Version**: 0.115.0 or higher
**Rationale**:
- Native async/await support
- Automatic OpenAPI documentation
- Pydantic integration for validation
- High performance (on par with Node.js/Go)
- Type hints for IDE support

**Key Features Used**:
- Automatic request validation
- Response model serialization
- Dependency injection (`Depends()`)
- Lifespan events for startup/shutdown
- CORS middleware
- Automatic `/docs` and `/redoc` endpoints

**Example**:
```python
@router.post("/", response_model=FeatureEngineeringReport)
async def run_feature_engineering(
    request: FeatureEngineeringRequest,
    db: AsyncSession = Depends(get_db),
) -> FeatureEngineeringReport:
    # Type-safe, auto-validated
    ...
```

**Alternatives Considered**:
- ❌ **Flask**: No native async support
- ❌ **Django**: Too heavyweight for POC
- ✅ **FastAPI**: Best fit for async ML workflows

---

### LangGraph 0.2+

**Role**: Multi-agent workflow orchestration
**Version**: 0.2.0 or higher
**Rationale**:
- Built specifically for agent coordination
- Native state management
- Conditional routing between agents
- Checkpointing support (future)
- Streaming execution
- LangChain integration

**Key Features Used**:
- `StateGraph` for workflow definition
- `add_node()` for agent registration
- `add_conditional_edges()` for routing
- `compile(checkpointer=...)` for workflow creation with persistence
- `astream()` for async streaming execution
- **PostgreSQL Checkpointing** for state persistence and recovery

**Architecture**:
```python
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

workflow = StateGraph(WorkflowState)
workflow.add_node("data_processor", agent.execute)
workflow.add_edge("data_processor", "feature_selector")
workflow.add_conditional_edges("feature_selector", routing_fn, {...})

# Compile with PostgreSQL checkpointing
checkpointer = AsyncPostgresSaver(connection_pool)
await checkpointer.setup()  # Create checkpoint tables
compiled = workflow.compile(checkpointer=checkpointer)
```

**Alternatives Considered**:
- ❌ **Plain LangChain**: No built-in agent coordination
- ❌ **Custom Workflow Engine**: Reinventing the wheel
- ✅ **LangGraph**: Purpose-built for multi-agent systems

---

### PostgreSQL 16+

**Role**: Primary database for transaction data (local development)
**Version**: 16.0 or higher
**Rationale**:
- Production-like environment for POC
- Strong SQL support for complex queries
- JSON support for flexible schemas (future)
- Robust transaction handling
- Wide adoption and support

**Configuration**:
```yaml
# docker-compose.yml
services:
  postgres:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD: mysecretpassword
      POSTGRES_DB: fea_sample
    ports:
      - "5432:5432"
```

**Connection**:
```python
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/fea_sample
```

**Features Used**:
- Relational schema with foreign keys
- Indexes on frequently queried columns
- Transaction support (ACID)
- Connection pooling via asyncpg

---

### BigQuery

**Role**: Cloud-based data source and feature store (production option)
**Version**: Latest
**Rationale**:
- Production-ready for large-scale data
- Serverless, no infrastructure management
- Supports same SQL queries as PostgreSQL (with minor syntax differences)
- Scalable for millions of rows
- Integrated with GCP ecosystem

**Configuration**:
```bash
# Environment variables
FEATURE_STORE_BIGQUERY_CREDENTIALS=  # Empty for ADC
# OR
FEATURE_STORE_BIGQUERY_CREDENTIALS=/path/to/service-account.json
```

**Connection**:
```python
from google.cloud import bigquery

# Using Application Default Credentials
client = bigquery.Client(project="your-project-id")

# Using service account JSON
client = bigquery.Client.from_service_account_json(
    "/path/to/service-account.json",
    project="your-project-id"
)
```

**Features Used**:
- Same table schema as PostgreSQL
- Standard SQL dialect
- Dataset-based organization (equivalent to PostgreSQL schemas)
- Dynamic table creation for feature packs
- JSON field types for metadata

**Authentication**:
- **Application Default Credentials (ADC)**: Recommended for development
  ```bash
  gcloud auth application-default login
  ```
- **Service Account JSON**: Required for production
  ```bash
  export GOOGLE_APPLICATION_CREDENTIALS=/path/to/key.json
  ```

**Driver Set Configuration**:
```python
# Driver set with BigQuery backend
{
    "name": "bigquery_default",
    "type": "bigquery",
    "database_name": "your-gcp-project-id",
    "schema_name": "fea_sample",  # BigQuery dataset
    "connection_string": "/path/to/service-account.json"  # Or empty for ADC
}
```

**Alternatives Considered**:
- ✅ **PostgreSQL**: Better for local development
- ✅ **BigQuery**: Better for production scale

---

### SQLAlchemy 2.0+

**Role**: ORM for database operations
**Version**: 2.0.0 or higher
**Rationale**:
- Native async support (new in 2.0)
- Type-safe query building
- Migration support via Alembic
- Protection against SQL injection
- Pythonic database operations

**Key Features Used**:
- `mapped_column()` for column definitions
- `Mapped[T]` for type hints
- `async_sessionmaker` for session creation
- `select()` for queries with joins
- Relationship definitions

**Example**:
```python
class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(primary_key=True)
    amount: Mapped[Decimal] = mapped_column(DECIMAL(10, 2))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))

    # Relationship
    customer: Mapped["Customer"] = relationship(back_populates="transactions")
```

**Query Example**:
```python
query = (
    select(Transaction)
    .join(Transaction.market)
    .where(Transaction.market.has(code="US"))
    .limit(5000)
)
result = await session.execute(query)
```

---

### LangGraph Checkpoint Postgres

**Role**: Workflow state persistence
**Version**: 2.0.0 or higher
**Package**: `langgraph-checkpoint-postgres`
**Rationale**:
- Persist workflow state at each agent step
- Enable workflow recovery and auditing
- Support debugging and monitoring
- PostgreSQL-backed for production reliability

**Key Features**:
- Async checkpoint save/restore
- Automatic table creation
- Thread-based isolation
- Parent-child checkpoint relationships

**Implementation**:
```python
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

# Create async connection pool
pool = AsyncConnectionPool(
    conninfo="postgresql://user:pass@localhost:5432/db",
    min_size=1,
    max_size=10,
    kwargs={"autocommit": True, "prepare_threshold": 0},
    open=False
)
await pool.open()

# Initialize checkpointer
checkpointer = AsyncPostgresSaver(pool)
await checkpointer.setup()  # Creates 'checkpoints' table

# Compile workflow with persistence
compiled = workflow.compile(checkpointer=checkpointer)

# Execute with unique thread ID
await compiled.astream(state, config={"configurable": {"thread_id": "US_20251118_123456_abc123"}})
```

**Database Schema**:
```sql
CREATE TABLE checkpoints (
    thread_id TEXT,
    checkpoint_ns TEXT,
    checkpoint_id TEXT,
    parent_checkpoint_id TEXT,
    checkpoint BYTEA,
    metadata JSONB,
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
```

**Monitoring**:
- Query checkpoints via REST API
- Track workflow execution history
- Debug agent failures
- Audit compliance

---

### psycopg3

**Role**: PostgreSQL driver for checkpoint persistence
**Version**: 3.1.0 or higher
**Rationale**:
- Native async support (required by LangGraph)
- Connection pooling (`AsyncConnectionPool`)
- Binary protocol for performance
- Separate from asyncpg (used by SQLAlchemy)

**Why Both asyncpg and psycopg?**:
- **asyncpg**: Used by SQLAlchemy for application data (transactions, customers, etc.)
- **psycopg**: Used by LangGraph for checkpoint persistence
- Different use cases require different optimizations
- SQLAlchemy doesn't support psycopg's async yet
- LangGraph requires psycopg for its checkpoint backend

**Configuration**:
```python
# Application data: asyncpg
DATABASE_URL = "postgresql+asyncpg://user:pass@localhost:5432/fea_bq"

# Checkpoints: psycopg (URL converted automatically)
checkpoint_url = "postgresql://user:pass@localhost:5432/fea_bq"
```

---

### Pydantic 2.0+

**Role**: Data validation and serialization
**Version**: 2.0.0 or higher
**Rationale**:
- FastAPI native integration
- Type-safe data models
- Automatic validation
- JSON serialization
- Clear error messages

**Key Features Used**:
- `BaseModel` for data schemas
- `Field()` for validation rules
- `model_dump()` for serialization (replaces `.dict()`)
- Custom validators
- Nested models

**Example**:
```python
class FeatureEngineeringRequest(BaseModel):
    market: str = Field(..., description="Market code (e.g., US, MX)")
    start_date: datetime
    end_date: datetime
    max_features: int = Field(default=5, ge=1, le=20)
```

**Migration from v1**:
- `dict()` → `model_dump()`
- `parse_obj()` → `model_validate()`
- Config class → `ConfigDict`

---

### google-cloud-bigquery

**Role**: BigQuery Python client library
**Version**: 3.0.0 or higher
**Rationale**:
- Official Google Cloud client
- Native async support (via sync wrapper)
- Supports standard SQL queries
- Handles authentication automatically
- Type conversion for Python objects

**Installation**:
```bash
pip install google-cloud-bigquery
```

**Usage**:
```python
from google.cloud import bigquery

# Initialize client
client = bigquery.Client(project="project-id")

# Create dataset
dataset_id = f"{client.project}.fea_sample"
dataset = bigquery.Dataset(dataset_id)
client.create_dataset(dataset, exists_ok=True)

# Query data
query = """
SELECT * FROM `project.dataset.transactions`
WHERE market = 'US'
LIMIT 1000
"""
results = client.query(query).result()

# Insert data
table_id = f"{client.project}.dataset.table"
rows = [{"col1": "value1", "col2": 123}]
errors = client.insert_rows_json(table_id, rows)
```

**Key Features**:
- Automatic JSON serialization (requires type conversion)
- Schema inference and validation
- Batch insert operations
- Query result pagination
- Dataset and table management

**Type Conversion Requirements**:
```python
from decimal import Decimal
from datetime import datetime

# Convert Decimal to float
value = float(decimal_value)

# Convert datetime to ISO string
timestamp = datetime.utcnow().isoformat()
```

---

## AI/ML Technologies

### LangChain

**Role**: LLM abstraction layer
**Rationale**:
- Provider-agnostic LLM interface
- Supports Claude (Anthropic) and GPT (OpenAI)
- Message formatting
- Error handling

**Usage**:
```python
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

llm = ChatAnthropic(model="claude-sonnet-4-5", api_key=key)
response = await llm.ainvoke(messages)
```

### Anthropic SDK

**Role**: Claude API access
**Model**: `claude-sonnet-4-5` (previously `claude-3-5-sonnet-20240620`)
**Rationale**:
- Superior reasoning for feature selection
- Better instruction following
- Lower hallucination rates
- Competitive pricing

**Configuration**:
```bash
ANTHROPIC_API_KEY=sk-ant-api03-...
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-5
```

### OpenAI SDK

**Role**: GPT API access (alternative)
**Model**: `gpt-4o-mini`
**Rationale**:
- Cost-effective alternative to Claude
- Fast response times
- Widely adopted
- Good general-purpose performance

**Configuration**:
```bash
OPENAI_API_KEY=sk-...
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
```

---

## Data Processing

### NumPy

**Role**: Numerical computations
**Usage**: Statistical calculations, random sampling
**Example**:
```python
samples = np.random.normal(mean, std_dev, 100)
samples = np.clip(samples, min_value, max_value)
```

### Faker

**Role**: Synthetic data generation
**Usage**: Generate realistic customer names, addresses, emails
**Example**:
```python
from faker import Faker
fake = Faker()

customer = Customer(
    first_name=fake.first_name(),
    last_name=fake.last_name(),
    email=fake.email(),
)
```

---

## Development Tools

### Black

**Role**: Code formatter
**Config**: 88 character line length
**Rationale**: Consistent code style, no debates

```bash
black app/ tests/ scripts/
```

### Pytest

**Role**: Testing framework
**Features**: Fixtures, async support, parametrization
**Example**:
```python
@pytest.mark.asyncio
async def test_workflow():
    result = await workflow.execute(state)
    assert result.report is not None
```

### MyPy

**Role**: Static type checking
**Rationale**: Catch type errors before runtime
**Command**:
```bash
mypy app/ --strict
```

### Pre-commit Hooks

**Role**: Automated code quality checks
**Checks**: Black, mypy, trailing whitespace, YAML validation

---

## Infrastructure

### Docker

**Role**: Containerization (PostgreSQL only in POC)
**Usage**: PostgreSQL database container

```yaml
# docker-compose.yml
version: '3.8'
services:
  postgres:
    image: postgres:16
    volumes:
      - postgres_data:/var/lib/postgresql/data
```

### Uvicorn

**Role**: ASGI server for FastAPI
**Rationale**: Production-ready async server
**Command**:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Dependency Management

### Package Manager: pip

**Rationale**: User preference, simpler than Poetry for POC
**Files**:
- `requirements.txt` - Production dependencies
- `requirements-dev.txt` - Development dependencies

**Installation**:
```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### Virtual Environment

**Tool**: Python venv
**Setup**:
```bash
python -m venv env
source env/bin/activate  # Unix
env\Scripts\activate      # Windows
```

---

## Version Constraints

| Package | Minimum Version | Reason |
|---------|----------------|--------|
| **Python** | 3.12 | Modern type hints |
| **FastAPI** | 0.115.0 | Lifespan events |
| **SQLAlchemy** | 2.0.0 | Async support |
| **Pydantic** | 2.0.0 | FastAPI compatibility |
| **LangGraph** | 0.2.0 | StateGraph features |
| **PostgreSQL** | 16.0 | Latest stable |

---

## Technology Decision Log

### Why Not Microservices?

**Decision**: Monolithic application
**Rationale**:
- POC simplicity
- Faster development
- Lower operational overhead
- Can refactor to microservices in pilot

### Why Not GraphQL?

**Decision**: REST API
**Rationale**:
- Simpler for POC
- FastAPI automatic docs
- RESTful patterns well-understood
- Can add GraphQL layer later

### Why Not Redis?

**Decision**: No caching layer (yet)
**Rationale**:
- POC simplicity
- Limited concurrent users
- Can add in pilot for LLM response caching

### Why PostgreSQL Over SQLite?

**Decision**: PostgreSQL
**Rationale**:
- More production-like
- Better query capabilities
- Supports advanced features (JSON, full-text search)
- Migration path to production clearer

---

## Future Technology Considerations

### Pilot Additions

- **Redis**: Cache LLM responses, session data
- **Celery**: Background task processing
- **S3/Cloud Storage**: Feature pack storage
- **Prometheus**: Metrics collection
- **Grafana**: Metrics visualization
- **Sentry**: Error tracking

### Production Requirements

- **Kubernetes**: Container orchestration
- **BigQuery**: Production data source
- **Cloud SQL**: Managed PostgreSQL
- **Cloud Load Balancer**: Traffic distribution
- **Cloud IAM**: Authentication/authorization

---

## Standards Compliance

This stack follows organizational standards:

| Standard | Compliance | Notes |
|----------|-----------|-------|
| [Python Standards](https://github.com/your-org/standards/blob/main/backend/python.md) | ✅ Full | Black, type hints, docstrings |
| [Backend Stack](https://github.com/your-org/standards/blob/main/backend/tech-stack.md) | ✅ Full | FastAPI, PostgreSQL, SQLAlchemy |
| [Database Naming](https://github.com/your-org/standards/blob/main/database/naming-conventions.md) | ✅ Full | snake_case, plural tables |
| [Architecture Patterns](https://github.com/your-org/standards/blob/main/architecture/README.md) | ✅ Full | Async-first, type-safe |

---

## Related Documentation

- [System Architecture](./system-architecture.md) - How technologies fit together
- [Database Architecture](./database.md) - PostgreSQL schema details
- [API Architecture](./api.md) - FastAPI implementation
- [Deployment](./deployment.md) - Running the stack

---

*Part of the AI Feature Engineering Architecture Documentation*
