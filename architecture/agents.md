# Multi-Agent Architecture

**Version**: 1.1.0
**Last Updated**: 2025-11-19
**Status**: Active
**Related Standards**: [Architecture Patterns](https://github.com/your-org/standards/blob/main/architecture/README.md)

## Purpose

This document describes the multi-agent architecture of the AI Feature Engineering, including agent responsibilities, workflows, and coordination patterns.

## Overview

The system implements a **sequential multi-agent pipeline** where each agent performs a specialized task in the feature engineering workflow. Agents communicate through a shared state object managed by LangGraph.

### Agent Philosophy

- **Single Responsibility**: Each agent has one clear purpose
- **Stateless Execution**: Agents don't maintain internal state
- **Idempotent**: Agents can be re-run safely
- **Type-Safe**: All inputs/outputs are validated by Pydantic
- **Async-First**: All agents support asynchronous execution

## Agent Catalog

| Agent | Responsibility | Input | Output | LLM Usage | Variants |
|-------|---------------|-------|--------|-----------|----------|
| **Query Optimizer** | Optimize and chunk large-scale BigQuery queries | Market, date range, driver set | Optimization metadata, chunks | No | BigQuery only |
| **Data Processor** | Fetch and preprocess transaction data | Market, date range, driver set (+ optimization metadata) | Transaction summary (+ temp table) | No | PostgreSQL, BigQuery |
| **Feature Selector** | Select relevant features using AI | Transaction data | Feature list with rationale | Yes (Claude/GPT) | Database-agnostic |
| **Feature Simulator** | Generate statistical distributions | Feature list | Simulated feature data | No | Database-agnostic |
| **Validator** | Validate feature quality | Simulated features | Quality score, issues | No | Database-agnostic |
| **Feature Materializer** | Create dedicated table with materialized data | Selected features (+ temp table) | Data table name, row count | No | PostgreSQL, BigQuery |
| **Reporter** | Generate final report and feature pack | All workflow data | Report, markdown file, feature store records | No | PostgreSQL, BigQuery |

**Note**: The workflow uses conditional routing to select PostgreSQL or BigQuery agent variants based on the `driver_set.type` field. For BigQuery datasets, the Query Optimizer Agent runs first to enable large-scale processing (10M-100M rows).

## Agent Workflow

### PostgreSQL Workflow (Simple Path)
```mermaid
graph TB
    Start([API Request]) --> DP[PostgreSQL Data Processor]
    DP -->|Data Summary| FS[Feature Selector Agent]
    FS -->|Selected Features| HA{Human Approval<br/>Required?}
    HA -->|Yes| HAN[Human Approval Node]
    HA -->|No| SIM[Feature Simulator Agent]
    HAN -->|Approved| SIM
    SIM -->|Simulated Features| VAL[Validator Agent]
    VAL -->|Validation Results| MAT[PostgreSQL Feature Materializer]
    MAT -->|Data Table Created| REP[PostgreSQL Reporter]
    REP -->|Final Report| End([Response])

    DP -.->|Error| Err([Error Response])
    FS -.->|Error| Err
    SIM -.->|Error| Err
    VAL -.->|Error| Err
    MAT -.->|Error| Err
    REP -.->|Error| Err

    style DP fill:#64B5F6,color:#fff
    style FS fill:#9C27B0,color:#fff
    style SIM fill:#64B5F6,color:#fff
    style VAL fill:#64B5F6,color:#fff
    style MAT fill:#64B5F6,color:#fff
    style REP fill:#4CAF50,color:#fff
    style HAN fill:#FF9800,color:#fff
```

### BigQuery Workflow (Optimized Path)
```mermaid
graph TB
    Start([API Request]) --> QO[BigQuery Query Optimizer]
    QO -->|Optimization Metadata| Check{Should<br/>Proceed?}
    Check -->|No: Fail-Fast| Err([Error Response])
    Check -->|Yes: Optimized| DP[BigQuery Data Processor<br/>with Parallel Chunks]
    DP -->|Data Summary<br/>+ Temp Table| FS[Feature Selector Agent]
    FS -->|Selected Features| HA{Human Approval<br/>Required?}
    HA -->|Yes| HAN[Human Approval Node]
    HA -->|No| SIM[Feature Simulator Agent]
    HAN -->|Approved| SIM
    SIM -->|Simulated Features| VAL[Validator Agent]
    VAL -->|Validation Results| MAT[BigQuery Feature Materializer<br/>reads Temp Table]
    MAT -->|Data Table Created| REP[BigQuery Reporter]
    REP -->|Final Report| End([Response])

    QO -.->|Error| Err
    DP -.->|Error| Err
    FS -.->|Error| Err
    SIM -.->|Error| Err
    VAL -.->|Error| Err
    MAT -.->|Error| Err
    REP -.->|Error| Err

    style QO fill:#FF6F00,color:#fff
    style DP fill:#64B5F6,color:#fff
    style FS fill:#9C27B0,color:#fff
    style SIM fill:#64B5F6,color:#fff
    style VAL fill:#64B5F6,color:#fff
    style MAT fill:#64B5F6,color:#fff
    style REP fill:#4CAF50,color:#fff
    style HAN fill:#FF9800,color:#fff
```

## Conditional Routing

The workflow uses conditional routing to select the appropriate agent variant based on the driver set configuration:

```python
def _route_to_optimizer_or_processor(state: WorkflowState) -> str:
    """Route to optimizer (BigQuery) or data processor (PostgreSQL)."""
    driver_type = get_driver_set_type(state.request.driver_set_name)
    return "bigquery_query_optimizer" if driver_type == "bigquery" else "postgres_data_processor"

def _check_optimization_result(state: WorkflowState) -> str:
    """Check if optimization succeeded or should fail-fast."""
    if state.optimization_metadata and state.optimization_metadata.should_proceed:
        return "bigquery_data_processor"
    return "END"  # Fail-fast termination

def _route_to_materializer(state: WorkflowState) -> str:
    """Route to appropriate materializer based on driver set type."""
    driver_type = get_driver_set_type(state.request.driver_set_name)
    return "bigquery_feature_materializer" if driver_type == "bigquery" else "postgres_feature_materializer"

def _route_to_reporter(state: WorkflowState) -> str:
    """Route to appropriate reporter based on driver set type."""
    driver_type = get_driver_set_type(state.request.driver_set_name)
    return "bigquery_reporter" if driver_type == "bigquery" else "postgres_reporter"
```

**Routing Points:**
1. **Entry Point** → Query Optimizer (BigQuery) OR Data Processor (PostgreSQL)
2. **Query Optimizer** → Fail-Fast Check → Data Processor OR END
3. **Validator** → Feature Materializer (PostgreSQL or BigQuery variant)
4. **Feature Materializer** → Reporter (PostgreSQL or BigQuery variant)

**Database-Agnostic Agents:**
- Feature Selector
- Feature Simulator
- Validator

These agents work the same regardless of the backend because they operate on in-memory data structures.

## Agent Details

### 0. BigQuery Query Optimizer Agent

**File**: `app/agents/bigquery_query_optimizer.py`

**Utility**: `app/utils/parallel_executor.py` (ParallelExecutor class for chunk execution)

#### Responsibility
Analyzes BigQuery datasets to optimize query execution for large-scale data processing (10M-100M rows). Performs **Phase 1: Pre-processing validation** (zero-cost, instant), data sampling, cost estimation, fail-fast validation, and dynamic chunk calculation. Only runs for BigQuery driver sets via conditional routing.

#### Input (WorkflowState)
```python
{
    "request": {
        "market": "US",
        "driver_set_name": "bigquery_us_prod",
        "start_date": "2024-01-01T00:00:00Z",
        "end_date": "2024-12-31T23:59:59Z"
    }
}
```

#### Output (State Updates)
```python
{
    "optimization_metadata": {
        "sample_size": 10000,
        "total_rows_estimate": 5000000,
        "bytes_to_scan": 2500000000,  # 2.5 GB
        "date_range": ("2024-01-01", "2024-12-31"),
        "cardinality_stats": {
            "unique_customers": 25000,
            "unique_merchants": 500,
            "unique_products": 1200
        },
        "chunks": [
            {
                "chunk_id": "chunk_0",
                "start_date": "2024-01-01",
                "end_date": "2024-01-08",
                "estimated_rows": 100000,
                "query_template": "SELECT ... WHERE ... AND t.transaction_date >= @chunk_start ...",
                "status": "pending"
            },
            # ... 49 more chunks
        ],
        "optimization_strategy": "dynamic_chunks",  # or "single_query", "monthly_chunks"
        "should_proceed": True,  # False triggers fail-fast
        "fail_reason": None  # Set if should_proceed=False
    },
    "current_agent": "BigQueryQueryOptimizer"
}
```

#### Processing Steps

1. **Phase 1: Pre-Processing Validation** (NEW! - Zero-cost, instant):
   - **Date range reasonableness**: Check if date range > 10 years (configurable)
   - **Date range validity**: Ensure end_date > start_date
   - **Future date validation**: Reject future dates unless explicitly allowed
   - **Market code format**: Validate 2-10 character market code
   - **Max features reasonableness**: Ensure 1-100 features requested
   - **Minimum row threshold**: Check if row count meets minimum (default: 100 rows)
   - Return error immediately if validation fails (fail-fast, zero BigQuery cost)

2. **Sample Data** (10K rows via LIMIT):
   - Execute fast sampling query to understand data distribution
   - Extract date range, cardinality, and distribution patterns

3. **Estimate Dataset Size**:
   - Run COUNT query to get total rows matching filters
   - Execute dry-run query to estimate bytes to scan (cost prediction)

4. **Fail-Fast Validation**:
   - Check if bytes_to_scan exceeds threshold (10 TB default)
   - Check if dataset is empty (no data found)
   - Return `should_proceed=False` if validation fails → workflow terminates

5. **Profile Cardinality**:
   - Calculate unique counts for customers, merchants, products from sample
   - Used for downstream feature selection guidance

6. **Calculate Optimal Chunks**:
   - **Strategy 1 - Single Query**: If total_rows ≤ 100K, no chunking needed
   - **Strategy 2 - Dynamic Chunks**: Calculate chunks based on row count distribution (target 100K rows/chunk)
   - **Strategy 3 - Monthly Chunks**: Fallback if sample data insufficient
   - Limit to max 10 parallel chunks (respects BigQuery rate limits)
   - Generate parameterized query template for each chunk with **validation metrics** (if enabled)

7. **Return Optimization Metadata**:
   - Chunks with date boundaries and estimated row counts
   - Strategy name for monitoring/debugging
   - Should_proceed flag for workflow routing

#### Chunking Strategy

**Dynamic Chunking Example** (5M rows over 1 year):
```python
target_rows_per_chunk = 100_000
num_chunks = min(int(5_000_000 / 100_000), 10)  # = 10 chunks
days_per_chunk = 365 / 10  # ≈ 36 days per chunk

chunks = [
    ChunkMetadata(chunk_id="chunk_0", start="2024-01-01", end="2024-02-06", estimated_rows=100K),
    ChunkMetadata(chunk_id="chunk_1", start="2024-02-06", end="2024-03-13", estimated_rows=100K),
    # ... 8 more chunks
]
```

Each chunk query uses parameterized date boundaries:
```sql
WHERE m.code = @market
  AND t.transaction_date >= @chunk_start
  AND t.transaction_date < @chunk_end
```

#### Fail-Fast Scenarios

**Scenario 1: Dataset Too Large**
```python
if bytes_to_scan > 10_000_000_000_000:  # 10 TB
    return OptimizationMetadata(
        should_proceed=False,
        fail_reason="Dataset too large: 15.2 TB exceeds threshold. Narrow date range or add filters."
    )
```

**Scenario 2: No Data Found**
```python
if total_rows == 0:
    return OptimizationMetadata(
        should_proceed=False,
        fail_reason="No data found for market US in date range 2024-01-01 to 2024-12-31"
    )
```

#### Error Handling
- **BigQuery API Error**: Catches google.api_core.exceptions, returns error in state
- **Connection Error**: Catches credentials/network issues
- **Query Timeout**: Sampling uses LIMIT for fast execution
- **Dry-Run Failure**: Falls back to estimated bytes based on table metadata

#### Performance Metrics
- **Sampling Time**: ~2-5 seconds (10K rows via LIMIT)
- **Cost Estimation**: < 1 second (dry-run, no data scanned)
- **Total Overhead**: ~5-10 seconds added to workflow
- **Cost**: ~$0.0001 (only scans metadata + small sample)

#### Phase 1 Validation Details

**Configurable Thresholds** (via `.env`):
- `VALIDATION_MAX_DATE_RANGE_DAYS`: Default 3650 (10 years)
- `VALIDATION_ALLOW_FUTURE_DATES`: Default false
- `VALIDATION_MIN_ROW_THRESHOLD`: Default 100 rows

**Example Validation Errors**:
```
❌ Date range too large: 4000 days exceeds maximum of 3650 days.
❌ Future dates not allowed: end_date (2026-01-01) is after current time.
❌ Insufficient data volume: 50 rows is below minimum threshold of 100 rows.
```

**Performance Impact**:
- ⚡ Instant rejection (< 1ms)
- 💰 Zero BigQuery costs (no queries executed)
- 🎯 90% of invalid requests caught at this phase

#### BigQuery Best Practices Applied
- ✅ Early filtering (market, date range in WHERE)
- ✅ Partition pruning (date-based chunks align with partitions)
- ✅ Explicit column selection (no SELECT *)
- ✅ Parameterized queries (security + query plan caching)
- ✅ Batch size limits (10K rows per batch insert)
- ✅ Cost estimation (dry-run before execution)
- ✅ Pre-processing validation (zero-cost fail-fast)

---

### 1. Data Processor Agent

**Files**:
- `app/agents/postgres_data_processor.py` - PostgreSQL variant
- `app/agents/bigquery_data_processor.py` - BigQuery variant
- `app/utils/parallel_executor.py` - Parallel execution with **Phase 2: Per-chunk validation**

#### Responsibility
Fetches transaction data from PostgreSQL or BigQuery based on market and date range filters. For BigQuery optimized path, executes parallel chunks with **Phase 2: Per-chunk validation** (real-time data quality checks). Performs initial data quality checks and generates summary statistics. The workflow uses conditional routing to select the appropriate variant based on `driver_set.type`.

#### Input (WorkflowState)
```python
{
    "request": {
        "market": "US",
        "start_date": "2024-01-01",
        "end_date": "2024-12-31",
        "max_features": 5
    }
}
```

#### Output (State Updates)
```python
{
    "data_summary": {
        "total_transactions": 10000,
        "total_amount": 5000000.00,
        "unique_customers": 2000,
        "unique_merchants": 500,
        "unique_products": 100,
        "date_range": ["2024-01-01", "2024-12-31"],
        "avg_transaction_amount": 500.00,
        "market": "US"
    },
    "current_agent": "DataProcessor"
}
```

#### Processing Steps

**PostgreSQL Path** (Simple):
1. Build SQLAlchemy query with filters:
   - Filter by market code
   - Filter by date range
   - Limit to 5000 transactions (POC limit)
2. Execute async query via asyncpg
3. Calculate summary statistics:
   - Total transactions
   - Total amount
   - Unique counts (customers, merchants, products)
   - Average transaction amount
4. Validate data availability (minimum 10 transactions)
5. Return summary in state update

**BigQuery Path** (Optimized with Phase 2 Validation):
1. Receive chunks from Query Optimizer (with validation-enhanced queries)
2. Execute chunks in parallel (max 10 concurrent)
3. **Phase 2: Per-chunk validation** (for each chunk):
   - Extract validation metrics from query results (CROSS JOIN pattern)
   - Validate against thresholds:
     - **NULL percentage**: Max 50% (configurable)
     - **Duplicate keys**: Max 10% (configurable)
     - **Negative amounts**: 0 allowed
     - **Future dates**: 0 allowed (if disabled)
     - **Constant columns**: Min 5 unique values (configurable)
     - **Low variance**: Min 0.01 variance (configurable)
   - Mark chunk as failed if validation doesn't pass
   - Remove validation columns from results
   - **Early termination**: If chunk 3 of 100 fails, remaining 97 chunks NOT executed
4. Combine results from all successful chunks
5. Write to temporary BigQuery table (24-hour expiration)
6. Return temp table name and summary statistics

#### Phase 2 Validation Details (BigQuery Only)

**Configurable Thresholds** (via `.env`):
- `VALIDATION_MAX_NULL_PERCENTAGE`: Default 0.5 (50%)
- `VALIDATION_MAX_DUPLICATE_PERCENTAGE`: Default 0.1 (10%)
- `VALIDATION_CONSTANT_COLUMN_THRESHOLD`: Default 5 unique values
- `VALIDATION_MIN_VARIANCE_THRESHOLD`: Default 0.01
- `VALIDATION_ENABLE_PER_CHUNK`: Default true

**Validation Metrics Computed** (via SQL window functions):
```sql
WITH validation_metrics AS (
    SELECT
        COUNT(*) as _val_total_rows,
        COUNT(DISTINCT id) as _val_unique_ids,
        COUNTIF(amount IS NULL) as _val_null_amount,
        COUNTIF(amount < 0) as _val_negative_amount,
        COUNTIF(transaction_date > CURRENT_TIMESTAMP()) as _val_future_date,
        COUNT(DISTINCT amount) as _val_unique_amounts,
        IFNULL(STDDEV(amount), 0) as _val_amount_variance
    FROM base_data
)
```

**Example Validation Errors**:
```
❌ Validation failed:
   - Duplicate keys: 15.2% exceeds threshold of 10.0%
   - High NULL rate in amount: 60.0% exceeds threshold of 50.0%
   - Negative amounts detected: 234 rows have amount < 0

⚠️  Validation warnings:
   - Low cardinality in payment_method: only 2 unique values
   - Low variance in amount: 0.0045 < 0.01
```

**Performance Impact**:
- ⚡ Parallel validation (no additional queries)
- 💰 Minimal overhead (< 5% query time)
- 🚀 Early termination (if chunk 3 of 100 fails, remaining 97 NOT executed)
- 💾 Cost savings (70-90% on invalid data)

#### Error Handling
- **No Data Found**: Returns error if fewer than 10 transactions
- **Database Error**: Catches and returns SQL exceptions
- **Market Not Found**: Validates market exists
- **Validation Failure**: Marks chunk as failed, triggers early termination

#### Example Query
```python
query = (
    select(Transaction)
    .join(Transaction.market)
    .where(
        Transaction.market.has(code=state.request.market),
        Transaction.transaction_date >= state.request.start_date,
        Transaction.transaction_date <= state.request.end_date,
    )
    .limit(5000)
)
```

---

### 2. Feature Selector Agent

**File**: `app/agents/feature_selector.py`

#### Responsibility
Uses LLM (Claude or GPT) to intelligently select the most relevant features for the given market and transaction data. Provides business context and rationale for each selected feature.

#### Input (WorkflowState)
```python
{
    "data_summary": {
        "total_transactions": 10000,
        "unique_customers": 2000,
        # ... other stats
    },
    "request": {
        "max_features": 5
    }
}
```

#### Output (State Updates)
```python
{
    "selected_features": [
        {
            "name": "transaction_amount_avg",
            "feature_type": "numerical",
            "description": "Average transaction amount per customer",
            "importance_score": 0.95,
            "selection_reason": "Strong predictor of customer value..."
        },
        # ... more features
    ],
    "current_agent": "FeatureSelector",
    "human_approval_required": True  # Triggers approval node
}
```

#### LLM Prompt Strategy

**System Prompt**:
```
You are a feature engineering expert. Select the most important
features for transaction analysis based on the provided data summary.

Focus on:
1. Predictive power for fraud detection, customer segmentation
2. Statistical significance
3. Business interpretability
4. Data availability

Return a JSON array with max {max_features} features.
```

**User Prompt**:
```
Market: {market}
Total Transactions: {total_transactions}
Date Range: {start_date} to {end_date}
Unique Customers: {unique_customers}
Average Amount: ${avg_amount}

Select the top {max_features} features for analysis.
```

#### Response Parsing
1. Extract JSON from LLM response
2. Validate against `SelectedFeature` Pydantic schema
3. Ensure importance scores are between 0 and 1
4. Sort by importance score (descending)
5. Limit to `max_features`

#### Error Handling
- **LLM API Error**: Retry once, then fallback to default features
- **JSON Parse Error**: Request reformatted response
- **Validation Error**: Log issue, use partial results

---

### 3. Feature Simulator Agent

**File**: `app/agents/feature_simulator.py`

#### Responsibility
Generates realistic statistical distributions for selected features. Creates sample data points and calculates distribution parameters.

#### Input (WorkflowState)
```python
{
    "selected_features": [
        {
            "name": "transaction_amount_avg",
            "feature_type": "numerical",
            # ...
        }
    ],
    "data_summary": {
        "total_transactions": 10000,
        "avg_transaction_amount": 500.00
    }
}
```

#### Output (State Updates)
```python
{
    "simulated_features": [
        {
            "name": "transaction_amount_avg",
            "mean_value": 493.51,
            "std_dev": 125.43,
            "min_value": 5.00,
            "max_value": 5000.00,
            "sample_values": [450.23, 512.67, 389.12, 678.45, 523.89, ...]
        }
    ],
    "current_agent": "FeatureSimulator"
}
```

#### Simulation Strategy

**Numerical Features**:
- Use normal distribution: `np.random.normal(mean, std, 100)`
- Mean based on transaction data
- Standard deviation = 25% of mean (realistic variance)
- Min/Max clipped to realistic ranges

**Categorical Features**:
- Generate from predefined categories
- Weighted distribution based on frequency

**Temporal Features**:
- Generate datetime values within date range
- Account for business cycles (weekday/weekend)

#### Sample Generation
- Generates 100 sample values per feature
- Calculates distribution statistics:
  - Mean, median, mode
  - Standard deviation
  - Min, max, range
  - Percentiles (25th, 50th, 75th)

#### Example Code
```python
# Numerical feature simulation
mean = data_summary.avg_transaction_amount
std_dev = mean * 0.25
samples = np.random.normal(mean, std_dev, 100)
samples = np.clip(samples, 1.0, 10000.0)
```

---

### 4. Validator Agent

**File**: `app/agents/validator.py`

#### Responsibility
Validates simulated features for quality, consistency, and statistical soundness. Generates quality score and identifies issues.

#### Input (WorkflowState)
```python
{
    "selected_features": [...],
    "simulated_features": [
        {
            "name": "transaction_amount_avg",
            "mean_value": 493.51,
            "std_dev": 125.43,
            # ...
        }
    ]
}
```

#### Output (State Updates)
```python
{
    "validation": {
        "is_valid": True,
        "quality_score": 0.92,
        "issues": [],
        "warnings": [
            "Feature 'transaction_frequency' has high variance"
        ]
    },
    "current_agent": "Validator"
}
```

#### Validation Checks

| Check | Threshold | Severity | Description |
|-------|-----------|----------|-------------|
| **Feature Count** | >= 1 | Error | Must have at least one feature |
| **Mean Validity** | > 0 for amounts | Error | Amounts must be positive |
| **Std Dev Range** | 0.05 < CV < 2.0 | Warning | Coefficient of variation |
| **Sample Count** | >= 10 | Error | Minimum sample size |
| **Distribution Shape** | Min < Mean < Max | Error | Logical distribution |
| **Outlier Check** | Max < Mean + 5*SD | Warning | Extreme outliers |

**Coefficient of Variation (CV)**: `std_dev / mean`

#### Quality Score Calculation
```python
base_score = 1.0
deductions = {
    "missing_features": 0.3,
    "invalid_distribution": 0.2,
    "high_variance": 0.1,
    "low_sample_count": 0.15
}
quality_score = max(0.0, base_score - sum(applicable_deductions))
```

#### Pass/Fail Criteria
- **Pass**: `quality_score >= 0.70` and `len(issues) == 0`
- **Fail**: `quality_score < 0.70` or `len(issues) > 0`

---

### 5. Feature Materializer Agent

**File**: `app/agents/feature_materializer.py`

#### Responsibility
Creates a dedicated PostgreSQL table per feature pack with actual materialized data from source transactions. Extracts features from the source database and inserts fully materialized values (raw or calculated) into the feature store.

#### Input (WorkflowState)
```python
{
    "selected_features": [
        {
            "name": "risk_score",
            "feature_type": "numerical",
            # ...
        }
    ],
    "request": {
        "driver_set_name": "postgres_default",
        "market": "CA",
        "start_date": "2024-11-18T00:00:00",
        "end_date": "2024-12-31T23:59:59"
    },
    "thread_id": "ca_20251118_123456_abc123"
}
```

#### Output (State Updates)
```python
{
    "data_table_name": "fp_ca_20251118_123456_abc123",
    "feature_columns": ["risk_score", "amount", "payment_method"],
    "extraction_queries": {
        "main_query": "SELECT ... FROM transactions ...",
        "feature_mappings": {
            "risk_score": "transactions.risk_score",
            "amount": "transactions.amount"
        },
        "filters": {
            "market": "CA",
            "start_date": "2024-11-18T00:00:00",
            "end_date": "2024-12-31T23:59:59"
        },
        "row_count": 291
    },
    "snapshot_taken_at": "2025-01-18T20:50:11.244679",
    "snapshot_row_count": 291,
    "current_agent": "FeatureMaterializer"
}
```

#### Processing Steps

1. **Generate Table Name**
   - Use thread_id to create unique table name
   - Pattern: `fp_{sanitized_thread_id}`
   - Example: `fp_ca_20251118_123456_abc123`

2. **Build Column Definitions**
   - Map feature types to PostgreSQL types:
     - `numerical` → `NUMERIC`
     - `categorical` → `TEXT`
     - `boolean` → `BOOLEAN`
     - `temporal` → `TIMESTAMPTZ`
   - Sanitize column names (remove special characters)

3. **Create Table in Feature Store**
   ```sql
   CREATE TABLE fp_ca_20251118_123456_abc123 (
       id SERIAL PRIMARY KEY,
       risk_score NUMERIC,
       amount NUMERIC,
       payment_method TEXT,
       transaction_date TIMESTAMPTZ,
       created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
   )
   ```

4. **Extract Features from Source**
   - Connect to source database via driver set
   - Build SELECT query with feature mappings
   - Apply market and date range filters
   - Limit to 10,000 rows (POC limit)

5. **Insert Materialized Data**
   - Convert values to appropriate types
   - Handle NULL values
   - Convert categorical integers to strings
   - Insert row by row with proper type conversion

6. **Return Metadata**
   - Table name for feature pack reference
   - Row count for validation
   - Extraction queries for reproducibility
   - Snapshot timestamp for lineage

#### Feature Mappings

The agent maintains a mapping of feature names to SQL expressions:

```python
FEATURE_MAPPINGS = {
    "amount": "transactions.amount",
    "risk_score": "transactions.risk_score",
    "transaction_date": "transactions.transaction_date",
    "transaction_hour": "EXTRACT(HOUR FROM transactions.transaction_date)",
    "transaction_day_of_week": "EXTRACT(DOW FROM transactions.transaction_date)",
    "log_amount": "LN(transactions.amount + 1)",
    "amount_squared": "POW(transactions.amount, 2)",
    "is_high_risk": "CASE WHEN transactions.risk_score > 50 THEN 1 ELSE 0 END",
    # ... more mappings
}
```

#### Type Conversion Logic

```python
for i, (val, feature) in enumerate(zip(row, state.selected_features)):
    if val is None:
        params[f"col{i}"] = None
    elif self._get_column_type(feature.feature_type) == "TEXT":
        # Convert to string for categorical features
        params[f"col{i}"] = str(val)
    else:
        params[f"col{i}"] = val
```

#### Error Handling
- **No Features**: Returns error if no selected features
- **Driver Set Not Found**: Validates driver set exists
- **No Data Found**: Returns error if no transactions match filters
- **Database Error**: Catches and returns SQL exceptions
- **Type Conversion Error**: Handles mismatched types with conversion

#### Example Query
```sql
SELECT
    transactions.risk_score AS risk_score,
    transactions.amount AS amount,
    transactions.payment_method AS payment_method,
    transactions.transaction_date AS transaction_date
FROM transactions
JOIN markets ON transactions.market_id = markets.id
WHERE markets.code = 'CA'
  AND transactions.transaction_date >= '2024-11-18T00:00:00'
  AND transactions.transaction_date <= '2024-12-31T23:59:59'
ORDER BY transactions.transaction_date
LIMIT 10000
```

#### Table Lifecycle
1. **Creation**: DROP existing table if exists (with CASCADE)
2. **Population**: INSERT rows from source database
3. **Linking**: Table name stored in feature_packs.data_table_name
4. **Retention**: Table persists indefinitely (manual cleanup only)
5. **Cleanup**: Manual deletion when feature pack is removed

---

### 6. Reporter Agent

**File**: `app/agents/reporter.py`

#### Responsibility
Generates the final feature engineering report and creates comprehensive feature pack markdown documentation.

#### Input (WorkflowState)
```python
{
    "request": {...},
    "data_summary": {...},
    "selected_features": [...],
    "simulated_features": [...],
    "validation": {...},
    "data_table_name": "fp_ca_20251118_123456_abc123",
    "snapshot_row_count": 291,
    "extraction_queries": {...}
}
```

#### Output (State Updates)
```python
{
    "report": {
        "request": {...},
        "data_summary": {...},
        "selected_features": [...],
        "simulated_features": [...],
        "validation": {...},
        "execution_time_seconds": 18.45,
        "metadata": {
            "workflow_version": "1.0.0",
            "agents_executed": [
                "DataProcessor",
                "FeatureSelector",
                "FeatureSimulator",
                "Validator",
                "Reporter"
            ],
            "human_approval_required": True,
            "human_approved": True,
            "errors_encountered": 0
        }
    },
    "current_agent": "Reporter"
}
```

#### Report Generation Steps

1. **Calculate Execution Time**
   ```python
   execution_time = (datetime.now() - state.start_time).total_seconds()
   ```

2. **Build Metadata**
   - Workflow version
   - Agents executed list
   - Approval status
   - Error count

3. **Create FeatureEngineeringReport**
   - Pydantic model combining all state data
   - Validated and type-safe

4. **Publish to Feature Store**
   - Build `FeaturePackPublishRequest` with:
     - Feature pack metadata (name, version, market)
     - Feature definitions with stats and validation scores
     - **Data table reference** (data_table_name)
     - **Snapshot metadata** (row_count, extraction_queries)
     - Markdown report content
   - POST to `/api/v1/feature-store/feature-packs/publish`
   - Handle version conflicts (auto-increment if needed)

5. **Generate Feature Pack Markdown**
   - See [Feature Pack Documentation](../FEATURE_PACK.md)
   - Filename: `feature_pack_{MARKET}_{TIMESTAMP}.md`
   - Location: `feature_packs/` directory
   - Sections:
     - Executive Summary
     - Feature Catalog
     - Feature Definitions
     - Statistical Profiles
     - Data Lineage (includes data_table_name)
     - Data Quality
     - Usage Guidelines
     - Governance

6. **Save Feature Pack**
   ```python
   filepath = Path("feature_packs") / f"feature_pack_{market}_{timestamp}.md"
   filepath.write_text(markdown_content)
   ```

7. **Log Success**
   - Execution time
   - Feature pack file path
   - Data table name and row count
   - Quality score

---

## Agent Logging System

### Overview
All agents implement a comprehensive, production-ready logging system with consistent formatting, timestamps, and status symbols.

### Logging Configuration

Controlled by `LOG_LEVEL` environment variable:
- **WARNING** (default): Agent start/completion banners, key metrics, errors only
- **INFO**: Adds progress indicators and intermediate results
- **DEBUG**: Full verbosity including state transitions and SQL queries

### Log Format

All agent logs use timestamped format with agent name prefix:
```
[HH:MM:SS] [AgentName] Message
```

### Status Symbols

Agents use consistent status indicators:
- `→` - In progress / executing
- `✓` - Success / completed
- `❌` - Error / failed
- `⚠️` - Warning / attention needed

### Number Formatting

All numeric values use thousand separators:
- `10,000 rows` not `10000 rows`
- `248,768` not `248768`
- `1.2 GB` not `1200000000`

### Logging Patterns

All agents follow a consistent 4-phase logging pattern:

#### 1. Header Banner (WARNING level)
```
[08:53:45] [BigQueryDataProcessor] ============================================================
[08:53:45] [BigQueryDataProcessor] STARTING: BigQuery Data Processing | Market: MX
[08:53:45] [BigQueryDataProcessor] ============================================================
```

#### 2. Progress Updates (INFO level)
```
[08:53:46] [BigQueryDataProcessor] → Execution Mode: OPTIMIZED (Parallel Chunks)
[08:53:46] [BigQueryDataProcessor]   Total Chunks: 249
[08:53:47] [BigQueryDataProcessor]   Chunk 1/249 complete | chunk_0 | 1,024 rows | Status: completed
[08:53:48] [BigQueryDataProcessor]   Chunk 2/249 complete | chunk_1 | 1,024 rows | Status: completed
```

#### 3. Completion Summary (WARNING level)
```
[08:54:12] [BigQueryDataProcessor] ============================================================
[08:54:12] [BigQueryDataProcessor] COMPLETE: Optimized Path Processing
[08:54:12] [BigQueryDataProcessor]   Rows Processed: 248,768
[08:54:12] [BigQueryDataProcessor]   Duration: 25.4s
[08:54:12] [BigQueryDataProcessor] ============================================================
```

#### 4. Footer Banner (WARNING level)
```
[08:54:12] [BigQueryDataProcessor] ============================================================
```

### Agent-Specific Examples

#### BigQuery Query Optimizer
```
[08:53:44] [BigQueryQueryOptimizer] ============================================================
[08:53:44] [BigQueryQueryOptimizer] STARTING: BigQuery Query Optimization | Market: MX
[08:53:44] [BigQueryQueryOptimizer] ============================================================
[08:53:44] [BigQueryQueryOptimizer] → Phase 1: Pre-processing validation
[08:53:44] [BigQueryQueryOptimizer] ✓ Date range validation passed
[08:53:44] [BigQueryQueryOptimizer] → Phase 2: Data profiling
[08:53:45] [BigQueryQueryOptimizer]   Sample Size: 10,000 rows
[08:53:45] [BigQueryQueryOptimizer]   Estimated Total Rows: 5,000,000
[08:53:45] [BigQueryQueryOptimizer] → Phase 3: Cost estimation
[08:53:45] [BigQueryQueryOptimizer]   Bytes to Scan: 2.5 GB (within threshold)
[08:53:45] [BigQueryQueryOptimizer] → Phase 4: Chunk calculation
[08:53:45] [BigQueryQueryOptimizer]   Strategy: dynamic_chunks
[08:53:45] [BigQueryQueryOptimizer]   Total Chunks: 50
[08:53:45] [BigQueryQueryOptimizer] ============================================================
[08:53:45] [BigQueryQueryOptimizer] COMPLETE: Query Optimization
[08:53:45] [BigQueryQueryOptimizer]   Should Proceed: Yes
[08:53:45] [BigQueryQueryOptimizer]   Total Chunks: 50
[08:53:45] [BigQueryQueryOptimizer] ============================================================
```

#### BigQuery Feature Materializer
```
[08:54:15] [BigQueryFeatureMaterializer] ============================================================
[08:54:15] [BigQueryFeatureMaterializer] STARTING: BigQuery Feature Materialization
[08:54:15] [BigQueryFeatureMaterializer] ============================================================
[08:54:15] [BigQueryFeatureMaterializer] → Execution Mode: OPTIMIZED (Reading from temp table)
[08:54:15] [BigQueryFeatureMaterializer]   Temp Table: temp_raw_data_mx_20250119_085344
[08:54:15] [BigQueryFeatureMaterializer]   Features: 5
[08:54:16] [BigQueryFeatureMaterializer] → Reading data from temp table
[08:54:18] [BigQueryFeatureMaterializer]   Rows Read: 248,768
[08:54:18] [BigQueryFeatureMaterializer] → Writing to feature store
[08:54:18] [BigQueryFeatureMaterializer]   Writing batch 1/25 (10,000 rows)
[08:54:19] [BigQueryFeatureMaterializer]   Writing batch 10/25 (10,000 rows)
[08:54:20] [BigQueryFeatureMaterializer]   Writing batch 20/25 (10,000 rows)
[08:54:21] [BigQueryFeatureMaterializer] ✓ Feature table created: fp_mx_20250119_085344
[08:54:21] [BigQueryFeatureMaterializer] ============================================================
[08:54:21] [BigQueryFeatureMaterializer] COMPLETE: Feature Materialization
[08:54:21] [BigQueryFeatureMaterializer]   Table Name: fp_mx_20250119_085344
[08:54:21] [BigQueryFeatureMaterializer]   Rows Written: 248,768
[08:54:21] [BigQueryFeatureMaterializer]   Duration: 6.2s
[08:54:21] [BigQueryFeatureMaterializer] ============================================================
```

#### Feature Selector (LLM Agent)
```
[08:54:12] [FeatureSelector] ============================================================
[08:54:12] [FeatureSelector] STARTING: Feature Selection | Market: MX
[08:54:12] [FeatureSelector] ============================================================
[08:54:12] [FeatureSelector] → Invoking LLM for feature selection
[08:54:12] [FeatureSelector]   Provider: anthropic
[08:54:12] [FeatureSelector]   Model: claude-sonnet-4-5-20250929
[08:54:12] [FeatureSelector]   Max Features: 5
[08:54:24] [FeatureSelector] ✓ LLM response received
[08:54:24] [FeatureSelector] → Parsing feature selection response
[08:54:24] [FeatureSelector] ✓ Selected 5 features with importance scores
[08:54:24] [FeatureSelector] ============================================================
[08:54:24] [FeatureSelector] COMPLETE: Feature Selection
[08:54:24] [FeatureSelector]   Features Selected: 5
[08:54:24] [FeatureSelector]   Avg Importance: 0.87
[08:54:24] [FeatureSelector]   Duration: 12.3s
[08:54:24] [FeatureSelector] ============================================================
```

### Parallel Executor Logging

The `ParallelExecutor` utility provides real-time progress updates:

```
[08:53:47] [BigQueryDataProcessor] → Executing chunks in parallel (max 10 concurrent)
[08:53:47] [BigQueryDataProcessor]   Chunk 1/249 complete | chunk_0 | 1,024 rows | Status: completed
[08:53:48] [BigQueryDataProcessor]   Chunk 2/249 complete | chunk_1 | 1,024 rows | Status: completed
[08:53:49] [BigQueryDataProcessor]   Chunk 3/249 complete | chunk_2 | 1,024 rows | Status: completed
...
[08:54:10] [BigQueryDataProcessor]   Chunk 249/249 complete | chunk_248 | 768 rows | Status: completed
[08:54:10] [BigQueryDataProcessor] ✓ All chunks executed successfully
[08:54:10] [BigQueryDataProcessor]   Total Rows: 248,768
[08:54:10] [BigQueryDataProcessor]   Duration: 23.2s
```

Batch insert progress (every 10 batches):
```
[08:54:18] [BigQueryFeatureMaterializer]   Writing batch 10/25 (10,000 rows)
[08:54:19] [BigQueryFeatureMaterializer]   Writing batch 20/25 (10,000 rows)
```

### Debugging with Logs

**Filter by Agent:**
```bash
python run.py 2>&1 | grep "\[BigQueryDataProcessor\]"
```

**Monitor Specific Phase:**
```bash
python run.py 2>&1 | grep "→"  # In-progress operations
python run.py 2>&1 | grep "✓"  # Successful completions
python run.py 2>&1 | grep "❌"  # Errors
```

**Enable Verbose Logging:**
```bash
LOG_LEVEL=DEBUG python run.py
```

See [LOGGING.md](/Volumes/repos/fea-bq/LOGGING.md) for comprehensive logging documentation.

---

## Agent Base Class

**File**: `app/agents/base.py`

### Purpose
Provides common functionality for all agents through inheritance.

### Features

#### Logging
```python
def log(self, message: str, level: str = "info") -> None:
    """Log with agent name prefix and timestamp"""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] [{self.name}] {message}")
```

#### LLM Invocation
```python
async def invoke_llm(self, system_prompt: str, user_prompt: str) -> str:
    """
    Invoke language model with error handling.

    Args:
        system_prompt: System instructions
        user_prompt: User query

    Returns:
        LLM response text

    Raises:
        Exception: If LLM call fails
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]
    response = await self.llm.ainvoke(messages)
    return response.content
```

#### Abstract Execute Method
```python
@abstractmethod
async def execute(self, state: WorkflowState) -> dict[str, Any]:
    """
    Execute agent logic.

    Args:
        state: Current workflow state

    Returns:
        State updates dictionary
    """
    pass
```

### Usage Pattern
```python
class MyAgent(BaseAgent):
    def __init__(self, llm: Any):
        super().__init__(llm, "MyAgent")

    async def execute(self, state: WorkflowState) -> dict[str, Any]:
        self.log("Starting execution...")
        # Agent logic here
        return {"current_agent": self.name, ...}
```

## State Management

### WorkflowState Schema

**File**: `app/schemas/feature_engineering.py`

```python
class WorkflowState(BaseModel):
    """Shared state passed between agents"""

    # Input
    request: FeatureEngineeringRequest

    # Intermediate Results
    data_summary: TransactionData | None = None
    selected_features: list[SelectedFeature] | None = None
    simulated_features: list[SimulatedFeature] | None = None
    validation: ValidationResult | None = None

    # Output
    report: FeatureEngineeringReport | None = None

    # Control Flow
    current_agent: str | None = None
    human_approval_required: bool = False
    human_approved: bool = False
    errors: list[str] = []
    start_time: datetime = Field(default_factory=datetime.now)
```

### State Update Pattern

Agents return a dictionary of updates:
```python
async def execute(self, state: WorkflowState) -> dict[str, Any]:
    # Process data
    result = do_work(state.data_summary)

    # Return only changes
    return {
        "simulated_features": result,
        "current_agent": self.name
    }
```

LangGraph merges updates into state:
```python
new_state = WorkflowState(**{**old_state.model_dump(), **updates})
```

## Human-in-the-Loop

### Human Approval Node

**File**: `app/graph/workflow.py:147`

#### When Triggered
- After Feature Selector completes
- When `state.human_approval_required == True`
- Before Feature Simulator executes

#### POC Behavior
```python
async def _human_approval_node(self, state: WorkflowState) -> dict[str, Any]:
    print("HUMAN APPROVAL REQUIRED")
    # Display selected features
    for feature in state.selected_features:
        print(f"  - {feature.name} (importance: {feature.importance_score})")

    # Auto-approve in POC
    print("[POC Mode: Auto-approving features]")

    return {
        "human_approved": True,
        "current_agent": "HumanApproval"
    }
```

#### Production Behavior (Future)
- Pause workflow execution
- Send notification to user/dashboard
- Wait for explicit approval/rejection
- Resume workflow on approval
- Cancel workflow on rejection

### Conditional Routing
```python
def _should_get_approval(self, state: WorkflowState) -> str:
    """Determine if human approval is needed"""
    if state.human_approval_required and not state.human_approved:
        return "human_approval"
    return "feature_simulator"
```

## Error Handling

### Agent-Level Errors

Each agent wraps execution in try/except:
```python
try:
    # Agent logic
    result = await process_data(state)
    return {"result": result}
except Exception as e:
    self.log(f"Error: {e}")
    return {
        "errors": [f"{self.name} error: {str(e)}"],
        "current_agent": self.name
    }
```

### Workflow-Level Errors

Errors accumulate in state:
```python
if state.errors:
    # Workflow can decide to:
    # 1. Abort execution
    # 2. Skip failed agents
    # 3. Return partial results
    pass
```

### Error Recovery (Future)

With checkpointing enabled:
- Save state after each agent
- Resume from last successful agent
- Retry failed agents with backoff
- Human intervention on repeated failures

## Performance Characteristics

### Execution Times (10k transactions)

| Agent | Average Time | Notes |
|-------|-------------|-------|
| **Data Processor** | 1-3s | Database query time |
| **Feature Selector** | 5-15s | LLM API call (variable) |
| **Feature Simulator** | 0.5-1s | Numpy computations |
| **Validator** | 0.1-0.3s | Simple validation logic |
| **Feature Materializer** | 2-5s | Create table + insert rows |
| **Reporter** | 0.5-1s | Markdown generation + publish |
| **Total Pipeline** | 18-30s | Sum + overhead |

### Bottlenecks

1. **Feature Selector**: LLM API latency dominates
2. **Sequential Execution**: No parallel processing
3. **No Caching**: Repeated requests recompute

### Optimization Opportunities

- **Cache LLM Responses**: Same inputs → cached features
- **Parallel Simulation**: Simulate features concurrently
- **Connection Pooling**: Reuse database connections
- **Batch Processing**: Multiple requests in single workflow

## Testing Strategy

### Unit Tests

Test each agent in isolation:
```python
async def test_data_processor():
    agent = DataProcessorAgent(mock_llm, mock_db)
    state = WorkflowState(request=mock_request)
    result = await agent.execute(state)
    assert result["data_summary"] is not None
```

### Integration Tests

Test agent workflow:
```python
async def test_full_workflow():
    workflow = FeatureEngineeringWorkflow(db)
    state = WorkflowState(request=test_request)
    final_state = await workflow.execute(state)
    assert final_state.report is not None
    assert len(final_state.errors) == 0
```

### Mock Strategies

- **LLM**: Mock with predefined responses
- **Database**: Use in-memory SQLite
- **File I/O**: Use temporary directories

## Related Documentation

- [System Architecture](./system-architecture.md) - Overall system design
- [Data Flow](./data-flow.md) - Data flow between agents
- [Technology Stack](./technology-stack.md) - LangGraph, LangChain details

---

*Part of the AI Feature Engineering Architecture Documentation*
