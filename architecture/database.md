# Database Architecture

**Version**: 1.1.0
**Last Updated**: 2025-11-19
**Status**: Active
**Related Standards**: [Database Naming Conventions](https://github.com/your-org/standards/blob/main/database/naming-conventions.md)

## Purpose

This document describes the database schema, design decisions, and data model for the AI Feature Engineering.

## Database Overview

This POC supports **multi-backend architecture** with both PostgreSQL and BigQuery:

### Backend Options

#### Option 1: PostgreSQL (Both Databases)
This POC uses **two PostgreSQL databases** for local development:

##### Database 1: fea_sample (Source Data)
- **Purpose**: Demo/POC transaction data storage + workflow state persistence
- **System**: PostgreSQL 16+
- **Driver**: asyncpg (via SQLAlchemy 2.0)
- **ORM**: SQLAlchemy 2.0
- **Migration Tool**: Alembic
- **Data Volume**: 10,000+ synthetic transactions
- **Tables**:
  - **Application Data**: 5 tables (markets, customers, merchants, products, transactions)
  - **Workflow State**: 1 table (checkpoints - auto-managed by LangGraph)

##### Database 2: fea_store (Feature Store)
- **Purpose**: Feature pack metadata and materialized feature data
- **System**: PostgreSQL 16+
- **Driver**: asyncpg (via SQLAlchemy 2.0)
- **ORM**: SQLAlchemy 2.0
- **Tables**:
  - **Metadata**: 3 tables (feature_packs, features, feature_pack_reports)
  - **Dynamic Data**: N tables (fp_* - one per feature pack, created on demand)

#### Option 2: BigQuery (Both Source and Feature Store)
- **Purpose**: Cloud-based data source and feature store
- **System**: Google BigQuery
- **Driver**: google-cloud-bigquery Python client
- **Schema**: Same table structure as PostgreSQL for consistency
- **Data Volume**: Configurable (10+ rows for demo)
- **Tables**: Same tables as PostgreSQL (markets, customers, merchants, products, transactions, feature_packs, features, feature_pack_reports, fp_*)
- **Authentication**: Application Default Credentials (ADC) or service account JSON
- **Configuration**: Driven by `driver_set` table with `type="bigquery"`

**Note**: The workflow uses **conditional routing** to select PostgreSQL or BigQuery agent variants based on the `driver_set.type` field. See [agents.md](./agents.md#conditional-routing) for routing details.

## Entity Relationship Diagrams

### Source Database (fea_sample)

```mermaid
erDiagram
    MARKETS ||--o{ TRANSACTIONS : "market_id"
    CUSTOMERS ||--o{ TRANSACTIONS : "customer_id"
    MERCHANTS ||--o{ TRANSACTIONS : "merchant_id"
    PRODUCTS ||--o{ TRANSACTIONS : "product_id"

    %% Workflow state persistence (managed by LangGraph)
    CHECKPOINTS {
        text thread_id PK
        text checkpoint_ns PK
        text checkpoint_id PK
        text parent_checkpoint_id
        bytea checkpoint "Serialized state"
        jsonb metadata
    }

    MARKETS {
        int id PK
        string code UK "US, MX, CA"
        string name
        timestamp created_at
        timestamp updated_at
    }

    CUSTOMERS {
        int id PK
        string customer_code UK
        string first_name
        string last_name
        string email
        string phone
        boolean is_active
        timestamp created_at
        timestamp updated_at
    }

    MERCHANTS {
        int id PK
        string merchant_code UK
        string name
        string category
        timestamp created_at
        timestamp updated_at
    }

    PRODUCTS {
        int id PK
        string product_code UK
        string name
        string category
        decimal unit_price
        timestamp created_at
        timestamp updated_at
    }

    TRANSACTIONS {
        int id PK
        string transaction_code UK
        int customer_id FK
        int merchant_id FK
        int product_id FK
        int market_id FK
        timestamp transaction_date
        decimal amount
        int quantity
        string payment_method
        string status
        timestamp created_at
        timestamp updated_at
    }
```

### Feature Store Database (fea_store)

```mermaid
erDiagram
    FEATURE_PACKS ||--o{ FEATURES : "feature_pack_id"
    FEATURE_PACKS ||--o{ FEATURE_PACK_REPORTS : "feature_pack_id"
    FEATURE_PACKS ||--o| FP_DYNAMIC : "data_table_name"

    FEATURE_PACKS {
        uuid id PK
        string name
        string version UK
        string market
        string status
        string driver_set_name
        timestamp start_date
        timestamp end_date
        string thread_id
        numeric workflow_execution_time
        timestamp snapshot_taken_at
        integer snapshot_row_count
        jsonb extraction_queries
        jsonb feature_columns
        string data_table_name FK
        timestamp created_at
        timestamp updated_at
        timestamp published_at
    }

    FEATURES {
        uuid id PK
        uuid feature_pack_id FK
        string name
        string feature_type
        numeric importance_score
        text rationale
        string data_type
        boolean nullable
        jsonb stats
        numeric validation_score
        jsonb quality_issues
        timestamp created_at
    }

    FEATURE_PACK_REPORTS {
        uuid id PK
        uuid feature_pack_id FK
        text report_content
        string report_format
        timestamp created_at
    }

    FP_DYNAMIC {
        serial id PK
        dynamic feature_columns "One column per feature"
        timestamp created_at
    }
```

**Note**: The `FP_DYNAMIC` entity represents the dynamic feature data tables (`fp_*`). Each feature pack has its own dedicated table with a schema defined by the selected features.

## Table Descriptions (fea_sample)

### markets

**Purpose**: Store market dimension data (US, Mexico, Canada, etc.)

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | PRIMARY KEY | Auto-incrementing ID |
| `code` | VARCHAR(10) | UNIQUE, NOT NULL | Market code (US, MX, CA) |
| `name` | VARCHAR(100) | NOT NULL | Full market name |
| `created_at` | TIMESTAMP | NOT NULL | Record creation timestamp |
| `updated_at` | TIMESTAMP | NOT NULL | Last update timestamp |

**Indexes**:
- PRIMARY KEY on `id`
- UNIQUE INDEX on `code`

**Sample Data**:
```sql
INSERT INTO markets (code, name) VALUES
('US', 'United States'),
('MX', 'Mexico'),
('CA', 'Canada');
```

**Model**: `app/models/market.py`

---

### customers

**Purpose**: Store customer dimension data

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | PRIMARY KEY | Auto-incrementing ID |
| `customer_code` | VARCHAR(50) | UNIQUE, NOT NULL | Business key |
| `first_name` | VARCHAR(100) | NOT NULL | First name |
| `last_name` | VARCHAR(100) | NOT NULL | Last name |
| `email` | VARCHAR(255) | NOT NULL | Email address |
| `phone` | VARCHAR(20) | NULL | Phone number |
| `is_active` | BOOLEAN | DEFAULT TRUE | Active status |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |
| `updated_at` | TIMESTAMP | NOT NULL | Last update |

**Indexes**:
- PRIMARY KEY on `id`
- UNIQUE INDEX on `customer_code`
- INDEX on `email` (for lookups)

**Sample Data**:
```sql
INSERT INTO customers (customer_code, first_name, last_name, email) VALUES
('CUST-0001', 'John', 'Doe', 'john.doe@example.com');
```

**Model**: `app/models/customer.py`

---

### merchants

**Purpose**: Store merchant/vendor dimension data

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | PRIMARY KEY | Auto-incrementing ID |
| `merchant_code` | VARCHAR(50) | UNIQUE, NOT NULL | Business key |
| `name` | VARCHAR(255) | NOT NULL | Merchant name |
| `category` | VARCHAR(100) | NULL | Business category |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |
| `updated_at` | TIMESTAMP | NOT NULL | Last update |

**Indexes**:
- PRIMARY KEY on `id`
- UNIQUE INDEX on `merchant_code`
- INDEX on `category` (for filtering)

**Categories**: Electronics, Groceries, Clothing, Restaurants, etc.

**Model**: `app/models/merchant.py`

---

### products

**Purpose**: Store product dimension data

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | PRIMARY KEY | Auto-incrementing ID |
| `product_code` | VARCHAR(50) | UNIQUE, NOT NULL | Business key (SKU) |
| `name` | VARCHAR(255) | NOT NULL | Product name |
| `category` | VARCHAR(100) | NULL | Product category |
| `unit_price` | DECIMAL(10,2) | NOT NULL | Base unit price |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |
| `updated_at` | TIMESTAMP | NOT NULL | Last update |

**Indexes**:
- PRIMARY KEY on `id`
- UNIQUE INDEX on `product_code`
- INDEX on `category`
- INDEX on `unit_price` (for range queries)

**Model**: `app/models/product.py`

---

### transactions

**Purpose**: Store transaction fact data (core table)

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | INTEGER | PRIMARY KEY | Auto-incrementing ID |
| `transaction_code` | VARCHAR(100) | UNIQUE, NOT NULL | Transaction ID |
| `customer_id` | INTEGER | FK → customers | Customer reference |
| `merchant_id` | INTEGER | FK → merchants | Merchant reference |
| `product_id` | INTEGER | FK → products | Product reference |
| `market_id` | INTEGER | FK → markets | Market reference |
| `transaction_date` | TIMESTAMP | NOT NULL | Transaction timestamp |
| `amount` | DECIMAL(10,2) | NOT NULL | Transaction amount |
| `quantity` | INTEGER | DEFAULT 1 | Quantity purchased |
| `payment_method` | VARCHAR(50) | NULL | Payment type |
| `status` | VARCHAR(50) | NULL | Transaction status |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |
| `updated_at` | TIMESTAMP | NOT NULL | Last update |

**Enums**:
```python
class PaymentMethod(str, Enum):
    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    CASH = "cash"
    DIGITAL_WALLET = "digital_wallet"

class TransactionStatus(str, Enum):
    COMPLETED = "completed"
    PENDING = "pending"
    CANCELLED = "cancelled"
    FAILED = "failed"
```

**Foreign Keys**:
```sql
FOREIGN KEY (customer_id) REFERENCES customers(id)
FOREIGN KEY (merchant_id) REFERENCES merchants(id)
FOREIGN KEY (product_id) REFERENCES products(id)
FOREIGN KEY (market_id) REFERENCES markets(id)
```

**Indexes**:
- PRIMARY KEY on `id`
- UNIQUE INDEX on `transaction_code`
- INDEX on `customer_id` (for customer queries)
- INDEX on `merchant_id` (for merchant queries)
- INDEX on `market_id` (for market filtering)
- COMPOSITE INDEX on `(market_id, transaction_date)` (primary query pattern)
- INDEX on `transaction_date` (for date range queries)
- INDEX on `amount` (for aggregations)

**Query Patterns**:
```sql
-- Primary query pattern (used by Data Processor Agent)
SELECT *
FROM transactions t
JOIN markets m ON t.market_id = m.id
WHERE m.code = 'US'
  AND t.transaction_date >= '2024-01-01'
  AND t.transaction_date <= '2024-12-31'
LIMIT 5000;
```

**Model**: `app/models/transaction.py`

---

### checkpoints

**Purpose**: Store LangGraph workflow state at each execution step (managed by LangGraph)

**Ownership**: Auto-managed by `langgraph-checkpoint-postgres` package

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `thread_id` | TEXT | PRIMARY KEY (composite) | Unique workflow execution ID |
| `checkpoint_ns` | TEXT | PRIMARY KEY (composite) | Checkpoint namespace |
| `checkpoint_id` | TEXT | PRIMARY KEY (composite) | Unique checkpoint ID (UUID) |
| `parent_checkpoint_id` | TEXT | NULL | Previous checkpoint in chain |
| `checkpoint` | BYTEA | NOT NULL | Serialized workflow state (binary) |
| `metadata` | JSONB | NULL | Step metadata (step number, source, parents) |

**Primary Key**:
```sql
PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
```

**Indexes** (auto-created by LangGraph):
- PRIMARY KEY on `(thread_id, checkpoint_ns, checkpoint_id)`
- Implicit index on `thread_id` for thread-based queries

**Thread ID Format**:
```
{market}_{timestamp}_{uuid}
Example: US_20251118_191509_bbf1b116
```

**Checkpoint Lifecycle**:
1. **Creation**: Automatically created at each workflow step
2. **Updates**: Immutable (new checkpoint per step)
3. **Deletion**: Via REST API (`DELETE /api/v1/checkpoints/{thread_id}`)
4. **Retention**: Indefinite (manual cleanup only)

**State Persistence**:
- **When**: After each agent execution (5-7 checkpoints per workflow)
- **What**: Complete `WorkflowState` Pydantic model serialized
- **Size**: ~5-15 KB per checkpoint (compressed)
- **Purpose**:
  - Debugging workflow failures
  - Auditing agent decisions
  - Monitoring execution progress
  - Recovery (future enhancement)

**Query Patterns**:
```sql
-- List all workflow executions
SELECT DISTINCT ON (thread_id)
    thread_id,
    checkpoint_id,
    parent_checkpoint_id,
    metadata
FROM checkpoints
ORDER BY thread_id, checkpoint_id DESC;

-- Get latest checkpoint for specific workflow
SELECT *
FROM checkpoints
WHERE thread_id = 'US_20251118_191509_bbf1b116'
ORDER BY checkpoint_id DESC
LIMIT 1;

-- Get checkpoint statistics
SELECT
    COUNT(*) as total_checkpoints,
    COUNT(DISTINCT thread_id) as unique_threads,
    pg_size_pretty(pg_total_relation_size('checkpoints')) as table_size
FROM checkpoints;
```

**Monitoring API**:
- `GET /api/v1/checkpoints/` - List all threads
- `GET /api/v1/checkpoints/{thread_id}` - Get thread details
- `DELETE /api/v1/checkpoints/{thread_id}` - Delete thread checkpoints
- `GET /api/v1/checkpoints/stats/summary` - Storage statistics

**Not Managed By**:
- ❌ SQLAlchemy (no ORM model)
- ❌ Alembic (no migrations)
- ✅ LangGraph (auto-creates schema on first use)

**Implementation**: `app/graph/workflow.py`

**Connection**:
```python
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

pool = AsyncConnectionPool(
    conninfo="postgresql://user:pass@localhost:5432/fea_bq",
    min_size=1,
    max_size=10,
    kwargs={"autocommit": True}
)
await pool.open()

checkpointer = AsyncPostgresSaver(pool)
await checkpointer.setup()  # Creates table if not exists
```

---

## Table Descriptions (fea_store)

### feature_packs

**Purpose**: Store feature pack metadata and versioning information

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY | Unique feature pack ID |
| `name` | VARCHAR(200) | NOT NULL | Feature pack name |
| `version` | VARCHAR(20) | NOT NULL | Semantic version (MAJOR.MINOR.PATCH) |
| `description` | TEXT | NULL | Feature pack description |
| `market` | VARCHAR(10) | NULL | Market code filter (US, MX, CA) |
| `status` | VARCHAR(20) | DEFAULT 'draft' | draft, published, deprecated, archived |
| `driver_set_name` | VARCHAR(100) | NULL | Source driver set reference |
| `start_date` | TIMESTAMP | NULL | Data extraction start date |
| `end_date` | TIMESTAMP | NULL | Data extraction end date |
| `thread_id` | VARCHAR(100) | NULL | LangGraph workflow thread ID |
| `workflow_execution_time` | NUMERIC(10,2) | NULL | Execution time in seconds |
| `snapshot_taken_at` | TIMESTAMP | NULL | When feature data was materialized |
| `snapshot_row_count` | INTEGER | NULL | Number of rows in feature table |
| `extraction_queries` | JSONB | NULL | SQL queries used for extraction |
| `feature_columns` | JSONB | NULL | Ordered list of feature column names |
| `data_table_name` | VARCHAR(200) | NULL | Name of dynamic feature table (fp_*) |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |
| `updated_at` | TIMESTAMP | NOT NULL | Last update |
| `published_at` | TIMESTAMP | NULL | Publication timestamp |

**Constraints**:
- UNIQUE INDEX on `(name, version)` - Prevent duplicate versions
- INDEX on `market` - Fast market-based queries
- INDEX on `status` - Filter by status
- INDEX on `thread_id` - Workflow lookup

**Model**: `app/models/feature_store.py::FeaturePack`

---

### features

**Purpose**: Store individual feature definitions within a feature pack

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY | Unique feature ID |
| `feature_pack_id` | UUID | FK → feature_packs, NOT NULL | Parent feature pack |
| `name` | VARCHAR(100) | NOT NULL | Feature name |
| `feature_type` | VARCHAR(20) | NOT NULL | numerical, categorical, boolean, temporal |
| `importance_score` | NUMERIC(5,4) | NULL | Feature importance (0-1) |
| `rationale` | TEXT | NULL | Selection rationale from LLM |
| `data_type` | VARCHAR(50) | NULL | int, float, string, boolean |
| `nullable` | BOOLEAN | DEFAULT FALSE | Whether feature can be null |
| `stats` | JSONB | NULL | Statistics (mean, std, distribution, etc.) |
| `validation_score` | NUMERIC(5,4) | NULL | Validation quality score (0-1) |
| `quality_issues` | JSONB | NULL | Array of quality issues |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |

**Foreign Keys**:
```sql
FOREIGN KEY (feature_pack_id) REFERENCES feature_packs(id) ON DELETE CASCADE
```

**Indexes**:
- PRIMARY KEY on `id`
- INDEX on `feature_pack_id`
- INDEX on `name` - Feature name lookups

**Model**: `app/models/feature_store.py::Feature`

---

### feature_pack_reports

**Purpose**: Store markdown documentation for each feature pack

**Columns**:
| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| `id` | UUID | PRIMARY KEY | Unique report ID |
| `feature_pack_id` | UUID | FK → feature_packs, NOT NULL | Parent feature pack |
| `report_content` | TEXT | NOT NULL | Full markdown report |
| `report_format` | VARCHAR(20) | DEFAULT 'markdown' | Report format |
| `created_at` | TIMESTAMP | NOT NULL | Record creation |

**Foreign Keys**:
```sql
FOREIGN KEY (feature_pack_id) REFERENCES feature_packs(id) ON DELETE CASCADE
```

**Indexes**:
- PRIMARY KEY on `id`
- INDEX on `feature_pack_id`

**Model**: `app/models/feature_store.py::FeaturePackReport`

---

### fp_* (Dynamic Feature Data Tables)

**Purpose**: Store materialized feature data with one table per feature pack

**Naming Convention**: `fp_{sanitized_thread_id}`
**Example**: `fp_ca_20251118_123456_abc123`

**Dynamic Schema** (varies by feature pack):
```sql
CREATE TABLE fp_ca_20251118_123456_abc123 (
    id SERIAL PRIMARY KEY,
    {feature_1} {type},  -- e.g., risk_score NUMERIC
    {feature_2} {type},  -- e.g., amount NUMERIC
    {feature_3} {type},  -- e.g., payment_method TEXT
    -- ... one column per feature
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Column Type Mapping**:
| Feature Type | PostgreSQL Type | Example |
|-------------|-----------------|---------|
| numerical | NUMERIC | `risk_score NUMERIC` |
| categorical | TEXT | `payment_method TEXT` |
| boolean | BOOLEAN | `is_fraudulent BOOLEAN` |
| temporal | TIMESTAMPTZ | `transaction_date TIMESTAMPTZ` |

**Characteristics**:
- **Fully Materialized**: Actual values from source transactions
- **Denormalized**: All features for one observation in a single row
- **Type-Safe**: Proper PostgreSQL types (not CSV strings)
- **Queryable**: Can be queried directly with standard SQL

**Creation**: Created dynamically by Feature Materializer agent during workflow execution

**Lifecycle**:
1. Created: `CREATE TABLE` during Feature Materializer step
2. Populated: `INSERT` rows from source database
3. Linked: Table name stored in `feature_packs.data_table_name`
4. Retention: Persists indefinitely (manual cleanup only)
5. Cleanup: Must be dropped manually (not CASCADE from feature_packs)

**Query Example**:
```sql
-- Get all feature data for a specific feature pack
SELECT fp.name, fp.version, fp.data_table_name, fp.snapshot_row_count
FROM feature_packs fp
WHERE fp.id = 'uuid';

-- Query the actual feature data
SELECT * FROM fp_ca_20251118_123456_abc123 LIMIT 100;
```

**No SQLAlchemy Model**: These tables are created dynamically and queried via raw SQL

**Implementation**: `app/agents/feature_materializer.py`

---

## Schema Design Principles

### Naming Conventions

Following [Database Naming Standards](https://github.com/your-org/standards/blob/main/database/naming-conventions.md):

✅ **Followed**:
- Tables: plural nouns (`customers`, `transactions`)
- Columns: snake_case (`first_name`, `transaction_date`)
- Foreign keys: `{table}_id` pattern (`customer_id`, `market_id`)
- Unique constraints: descriptive business keys (`customer_code`)
- Boolean columns: `is_*` prefix (`is_active`)

❌ **Avoided**:
- Abbreviations (`txn`, `cust`)
- CamelCase (`firstName`)
- Generic names (`data`, `info`)
- Reserved keywords

### Normalization

**Level**: 3NF (Third Normal Form)

**Dimension Tables** (2NF/3NF):
- markets, customers, merchants, products
- No transitive dependencies
- Single primary key
- No redundant data

**Fact Table** (Star Schema):
- transactions references all dimensions
- Denormalized for query performance
- Foreign keys to all dimension tables

### Timestamps

**Pattern**: `TimestampMixin` base class

```python
class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
```

**Benefits**:
- Track record creation time
- Track last modification time
- Audit trail capability
- Data quality monitoring

---

## Synthetic Data Generation

### Data Volume

| Table | Target Rows | Actual (typical) |
|-------|-------------|------------------|
| markets | 3-5 | 3 (US, MX, CA) |
| customers | 1,000-2,000 | ~2,000 |
| merchants | 200-500 | ~500 |
| products | 50-100 | ~100 |
| transactions | 10,000+ | ~10,000 |

### Generation Strategy

**Tool**: `scripts/generate_data.py`

**Process**:
1. Create dimension tables first (markets, customers, merchants, products)
2. Generate transactions with foreign key references
3. Use Faker for realistic data
4. Random but deterministic (seed-based)

**Faker Usage**:
```python
from faker import Faker
fake = Faker()

customer = Customer(
    customer_code=f"CUST-{i:04d}",
    first_name=fake.first_name(),
    last_name=fake.last_name(),
    email=fake.email(),
    phone=fake.phone_number(),
)
```

**Transaction Generation**:
```python
transaction = Transaction(
    transaction_code=f"TXN-{i:08d}",
    customer_id=random.choice(customer_ids),
    merchant_id=random.choice(merchant_ids),
    product_id=random.choice(product_ids),
    market_id=random.choice(market_ids),
    transaction_date=fake.date_time_between(
        start_date=start_date,
        end_date=end_date
    ),
    amount=Decimal(str(round(random.uniform(10, 1000), 2))),
    quantity=random.randint(1, 5),
    payment_method=random.choice(PaymentMethod),
    status=random.choice(TransactionStatus),
)
```

---

## Migration Strategy

### Tool: Alembic

**Config**: `alembic.ini`, `alembic/env.py`

**Auto-generation**:
```bash
# Generate migration from model changes
alembic revision --autogenerate -m "Add new column"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

### POC Approach

**Current**: Direct table creation via SQLAlchemy
```python
async with engine.begin() as conn:
    await conn.run_sync(Base.metadata.create_all)
```

**Rationale**:
- Simpler for POC/demo
- Faster iteration
- No migration history needed

**Pilot Approach**: Use Alembic migrations
- Version-controlled schema changes
- Safe production deployments
- Rollback capability

---

## Query Optimization

### Index Strategy

**High-Cardinality Indexes**:
- `transactions.transaction_code` (UNIQUE)
- `customers.customer_code` (UNIQUE)
- `customers.email`

**Filter Indexes**:
- `transactions.market_id` (frequent filter)
- `transactions.transaction_date` (range queries)

**Composite Indexes**:
- `(market_id, transaction_date)` - Primary query pattern
- Covers most Data Processor queries

### Query Performance

**Target**: < 2 seconds for 10k row query
**Actual**: 1-3 seconds (without optimizations)

**Optimization Techniques** (future):
- [ ] Partitioning by date/market
- [ ] Materialized views for aggregations
- [ ] Query result caching (Redis)
- [ ] Read replicas for analytics

---

## Data Quality

### Constraints

**NOT NULL Constraints**:
- All primary keys
- Business keys (codes)
- Critical foreign keys
- Transaction amounts

**UNIQUE Constraints**:
- Business keys (`customer_code`, `transaction_code`)
- Natural keys (`market.code`)

**Foreign Key Constraints**:
- All dimension references in transactions
- Ensures referential integrity
- Prevents orphaned records

**Check Constraints** (future):
```sql
ALTER TABLE transactions
ADD CONSTRAINT check_positive_amount
CHECK (amount > 0);
```

### Data Validation

**Application Layer** (Pydantic):
```python
class TransactionCreate(BaseModel):
    amount: Decimal = Field(gt=0, description="Must be positive")
    quantity: int = Field(ge=1, description="Must be at least 1")
```

**Database Layer** (SQLAlchemy):
```python
amount: Mapped[Decimal] = mapped_column(
    DECIMAL(10, 2),
    CheckConstraint('amount > 0'),
    nullable=False
)
```

---

## Security Considerations

### Current Implementation

✅ **Implemented**:
- Connection via asyncpg (parameterized queries)
- ORM prevents SQL injection
- Password in environment variable
- No sensitive data in POC

❌ **Not Implemented** (POC):
- Column-level encryption
- Row-level security
- Audit logging
- Data masking

### Pilot Requirements

- [ ] Encrypt connection (SSL/TLS)
- [ ] Encrypt sensitive columns (PII)
- [ ] Implement audit triggers
- [ ] Row-level security policies
- [ ] Data retention policies
- [ ] Backup and recovery procedures

---

## Connection Management

### Source Database (fea_sample)

**Connection URL**:
```python
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/fea_sample
```

**Engine Creation**:
```python
from sqlalchemy.ext.asyncio import create_async_engine

engine = create_async_engine(
    str(settings.database_url),
    echo=True,  # SQL logging in dev
    future=True,
    pool_size=5,
    max_overflow=10,
)
```

### Session Management

**Session Factory**:
```python
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)
```

**Dependency Injection**:
```python
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
```

**Usage in API**:
```python
@router.post("/")
async def endpoint(db: AsyncSession = Depends(get_db)):
    result = await db.execute(query)
    # Auto-committed on success, rolled back on error
```

### Feature Store Database (fea_store)

**Connection URL**:
```python
FEATURE_STORE_URL=postgresql+asyncpg://postgres:password@localhost:5432/fea_store
```

**Connection Manager**:
```python
from app.core.feature_store_connection import FeatureStoreConnectionManager

# Initialize on startup
await FeatureStoreConnectionManager.initialize(settings.feature_store_url)

# Use in code
async for db in FeatureStoreConnectionManager.get_session():
    result = await db.execute(select(FeaturePack))
    feature_packs = result.scalars().all()
```

**Configuration**:
- Pool size: 5
- Max overflow: 10
- Pool pre-ping: Enabled
- Auto-initialization on app startup
- Auto-disposal on app shutdown

**Implementation**: `app/core/feature_store_connection.py`

---

## Future Enhancements

### Pilot Database Changes

1. **Add User/Audit Tables** (fea_sample):
   - `users` - User accounts
   - `audit_log` - Change tracking
   - `api_requests` - Request logging

2. **Feature Pack Tagging** (fea_store):
   ```sql
   CREATE TABLE feature_pack_tags (
       id SERIAL PRIMARY KEY,
       feature_pack_id UUID REFERENCES feature_packs(id),
       tag VARCHAR(50) NOT NULL,
       created_at TIMESTAMP DEFAULT NOW()
   );
   ```

3. **Feature Lineage Tracking** (fea_store):
   ```sql
   CREATE TABLE feature_lineage (
       id SERIAL PRIMARY KEY,
       feature_id UUID REFERENCES features(id),
       source_table VARCHAR(100),
       source_column VARCHAR(100),
       transformation_sql TEXT,
       created_at TIMESTAMP DEFAULT NOW()
   );
   ```

4. **Feature Pack Partitioning** (fea_store):
   - Partition `fp_*` tables by date range
   - Improve query performance for large feature sets

---

## Related Documentation

- [System Architecture](./system-architecture.md) - Overall system design
- [Technology Stack](./technology-stack.md) - PostgreSQL, SQLAlchemy details
- [Data Flow](./data-flow.md) - How data flows through agents

---

*Part of the AI Feature Engineering Architecture Documentation*
