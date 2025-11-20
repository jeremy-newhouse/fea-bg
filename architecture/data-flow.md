# Data Flow

**Version**: 1.1.0
**Last Updated**: 2025-11-19
**Status**: Active
**Related Standards**: [Data Flow Patterns](https://github.com/your-org/standards/blob/main/architecture/data-flow.md)

## Purpose

This document describes how data flows through the AI Feature Engineering system, from API request to final feature pack generation.

## Overview

The system follows a **sequential pipeline pattern** where data flows through six specialized agents (with PostgreSQL/BigQuery variants for data access), each transforming and enriching the state. For BigQuery workflows, a **2-phase validation framework** ensures data quality at pre-processing (Phase 1) and per-chunk (Phase 2) stages.

**Multi-Backend Support**: The workflow uses conditional routing to select PostgreSQL or BigQuery agent variants based on the driver set configuration. Data flow remains consistent across backends, with only the data access layer varying.

**Validation Framework** (BigQuery only):
- **Phase 1**: Pre-processing validation (zero-cost, instant) - validates request parameters before any BigQuery queries
- **Phase 2**: Per-chunk validation (parallel, minimal overhead) - validates data quality during chunk execution with early termination

```mermaid
graph LR
    API[API Request] --> State1[Initial State]
    State1 --> DP[Data Processor]
    DP --> State2[+ Data Summary]
    State2 --> FS[Feature Selector]
    FS --> State3[+ Selected Features]
    State3 --> SIM[Feature Simulator]
    SIM --> State4[+ Simulated Features]
    State4 --> VAL[Validator]
    VAL --> State5[+ Validation Results]
    State5 --> REP[Reporter]
    REP --> State6[+ Final Report]
    State6 --> API2[API Response]

    style State1 fill:#E3F2FD
    style State2 fill:#C5E1A5
    style State3 fill:#FFF9C4
    style State4 fill:#FFCCBC
    style State5 fill:#D1C4E9
    style State6 fill:#C8E6C9
```

## Data Flow Stages

### Stage 0: API Request

**Input**: HTTP POST to `/feature-engineering`

**Request Body**:
```json
{
  "driver_set_name": "bigquery_default",
  "market": "US",
  "start_date": "2024-01-01T00:00:00",
  "end_date": "2024-12-31T23:59:59",
  "max_features": 5
}
```

**Transformations**:
1. JSON deserialization
2. Pydantic validation
3. Datetime parsing
4. Range validation

**Output**: `FeatureEngineeringRequest` object

**Validation**:
- ✅ Market is non-empty string
- ✅ Dates are valid datetime objects
- ✅ end_date > start_date
- ✅ max_features in range [1, 20]
- ✅ driver_set_name exists and is valid

---

### Stage 1: Initial State Creation

**Process**:
```python
initial_state = WorkflowState(
    request=validated_request,
    start_time=datetime.now()
)
```

**State Content**:
```python
{
    "request": FeatureEngineeringRequest,
    "data_summary": None,
    "selected_features": None,
    "simulated_features": None,
    "validation": None,
    "report": None,
    "current_agent": None,
    "human_approval_required": False,
    "human_approved": False,
    "errors": [],
    "start_time": datetime.now()
}
```

**Data Type**: `WorkflowState` (Pydantic model)
**Size**: ~500 bytes

---

### Stage 1.5: Query Optimizer Agent (BigQuery Only)

**Input State Fields Used**:
- `request.market`
- `request.start_date`
- `request.end_date`
- `request.driver_set_name`

**Processing Steps**:

1. **Phase 1: Pre-Processing Validation** (NEW! - Zero-cost, instant):
   ```python
   # Date range reasonableness check
   date_range_days = (end_date - start_date).days
   if date_range_days > 3650:  # 10 years
       return error("Date range too large")

   # Future date check
   if end_date > datetime.utcnow() and not ALLOW_FUTURE_DATES:
       return error("Future dates not allowed")

   # Minimum row threshold check
   if total_rows < 100:
       return error("Insufficient data volume")
   ```

2. **Sample Data** (10K rows)
3. **Estimate Dataset Size** (COUNT + dry-run)
4. **Fail-Fast Validation** (10 TB threshold)
5. **Calculate Optimal Chunks** (with validation metrics if enabled)

**Output State Update**:
```python
{
    "optimization_metadata": {
        "total_rows_estimate": 5000000,
        "chunks": [
            {
                "chunk_id": "chunk_0",
                "query_template": "SELECT ... WITH validation_metrics ...",
                # ... chunk details
            }
        ],
        "should_proceed": True,  # False triggers fail-fast
    }
}
```

**Validation Performance**:
- ⚡ Phase 1: < 1ms (instant rejection)
- 💰 Zero BigQuery costs (no queries if validation fails)
- 🎯 90% of invalid requests caught here

---

### Stage 2: Data Processor Agent

**Input State Fields Used**:
- `request.market`
- `request.start_date`
- `request.end_date`
- `optimization_metadata` (BigQuery only)

**Processing Steps**:

**PostgreSQL Path** (Simple):

1. **Database Query Construction**:
   ```python
   query = (
       select(Transaction)
       .join(Transaction.market)
       .where(
           Transaction.market.has(code=state.request.market),
           Transaction.transaction_date >= state.request.start_date,
           Transaction.transaction_date <= state.request.end_date
       )
       .limit(5000)
   )
   ```

**BigQuery Path** (Optimized with Phase 2 Validation):

1. **Parallel Chunk Execution**:
   ```python
   # Execute up to 10 chunks concurrently
   tasks = [
       executor.execute_query_async(
           query=chunk.query_template,  # Includes validation metrics
           query_params=params,
           chunk_metadata=chunk
       )
       for chunk in optimization_metadata.chunks
   ]
   results = await asyncio.gather(*tasks)
   ```

2. **Phase 2: Per-Chunk Validation** (for each chunk):
   ```python
   # Extract validation metrics from query results (CROSS JOIN pattern)
   val_metrics = first_row  # Same for all rows due to CROSS JOIN

   # Validate against thresholds
   duplicate_pct = (total_rows - unique_ids) / total_rows
   if duplicate_pct > 0.1:  # 10% threshold
       raise ValidationError("Duplicate keys exceed threshold")

   null_pct = null_count / total_rows
   if null_pct > 0.5:  # 50% threshold
       raise ValidationError("NULL percentage exceeds threshold")

   if negative_amounts > 0:
       raise ValidationError("Negative amounts detected")

   # Early termination: If chunk 3 fails, chunks 4-100 NOT executed
   ```

3. **Result Combination**:
   ```python
   # Combine successful chunks
   all_results = []
   for chunk_results, chunk_metadata in results:
       if chunk_metadata.status == "completed":
           all_results.extend(chunk_results)

   # Write to temporary BigQuery table
   temp_table = f"temp_raw_data_{thread_id}"
   await write_to_bigquery(temp_table, all_results)
   ```

3. **Statistical Aggregation** (both paths):
   ```python
   data_summary = TransactionData(
       total_transactions=len(transactions),
       total_amount=sum(t.amount for t in transactions),
       unique_customers=len(set(t.customer_id for t in transactions)),
       unique_merchants=len(set(t.merchant_id for t in transactions)),
       unique_products=len(set(t.product_id for t in transactions)),
       date_range=[min(t.transaction_date), max(t.transaction_date)],
       avg_transaction_amount=avg_amount,
       market=state.request.market
   )
   ```

**Output State Update**:
```python
{
    "data_summary": {
        "total_transactions": 10000,
        "total_amount": 5000000.00,
        "unique_customers": 2000,
        "unique_merchants": 500,
        "unique_products": 100,
        "date_range": ["2024-01-01T...", "2024-12-31T..."],
        "avg_transaction_amount": 500.00,
        "market": "US"
    },
    "current_agent": "DataProcessor"
}
```

**Data Transformations**:
- Database rows → Python objects (SQLAlchemy models or dicts)
- **Validation metrics extraction** (BigQuery only) → ChunkValidationResult
- Python objects → Statistical aggregates
- Aggregates → Pydantic model (TransactionData)

**Data Size**:
- PostgreSQL: 10k transaction rows → ~500 bytes summary
- BigQuery: 10M transaction rows → temp table + ~500 bytes summary

**Phase 2 Validation Performance** (BigQuery only):
- ⚡ Parallel validation (no additional queries)
- 💰 Minimal overhead (< 5% query time)
- 🚀 Early termination (if chunk 3 of 100 fails, remaining 97 NOT executed)
- 💾 Cost savings (70-90% on invalid data)

---

### Stage 3: Feature Selector Agent

**Input State Fields Used**:
- `data_summary` (all fields)
- `request.max_features`

**Processing Steps**:

1. **LLM Prompt Construction**:
   ```python
   system_prompt = """
   You are a feature engineering expert...
   Return JSON array with max {max_features} features.
   """

   user_prompt = f"""
   Market: {data_summary.market}
   Total Transactions: {data_summary.total_transactions:,}
   Date Range: {data_summary.date_range[0]} to {data_summary.date_range[1]}
   Unique Customers: {data_summary.unique_customers:,}
   Average Amount: ${data_summary.avg_transaction_amount:.2f}

   Select the top {max_features} features.
   """
   ```

2. **LLM API Call**:
   ```python
   messages = [
       {"role": "system", "content": system_prompt},
       {"role": "user", "content": user_prompt}
   ]
   response = await llm.ainvoke(messages)
   ```

3. **Response Parsing**:
   ```python
   features_data = json.loads(response.content)
   selected_features = [
       SelectedFeature(**feature)
       for feature in features_data
   ]
   ```

**Output State Update**:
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
    "human_approval_required": True,
    "current_agent": "FeatureSelector"
}
```

**Data Transformations**:
- Statistical summary → Text prompt (500 bytes → 1KB)
- Text prompt → LLM API call
- LLM JSON response → Python dict
- Python dict → List of Pydantic models

**Latency**: 5-15 seconds (LLM API call)

---

### Stage 3.5: Human Approval (Conditional)

**Triggered When**: `human_approval_required == True` AND `human_approved == False`

**Input State Fields Used**:
- `selected_features`

**Processing Steps** (POC - Auto-approve):
1. Display selected features to console
2. Auto-approve in POC mode
3. Update state

**Output State Update**:
```python
{
    "human_approved": True,
    "current_agent": "HumanApproval"
}
```

**Production Behavior** (Future):
- Pause workflow
- Send notification
- Wait for user approval
- Resume on approval

---

### Stage 4: Feature Simulator Agent

**Input State Fields Used**:
- `selected_features`
- `data_summary.avg_transaction_amount`
- `data_summary.total_transactions`

**Processing Steps**:

1. **For Each Selected Feature**:
   ```python
   for feature in state.selected_features:
       if feature.feature_type == "numerical":
           mean = calculate_mean(feature, data_summary)
           std_dev = mean * 0.25  # 25% variance
           samples = np.random.normal(mean, std_dev, 100)
           samples = np.clip(samples, min_val, max_val)
   ```

2. **Statistical Calculation**:
   ```python
   simulated_feature = SimulatedFeature(
       name=feature.name,
       mean_value=float(np.mean(samples)),
       std_dev=float(np.std(samples)),
       min_value=float(np.min(samples)),
       max_value=float(np.max(samples)),
       sample_values=samples.tolist()
   )
   ```

**Output State Update**:
```python
{
    "simulated_features": [
        {
            "name": "transaction_amount_avg",
            "mean_value": 493.51,
            "std_dev": 125.43,
            "min_value": 5.00,
            "max_value": 5000.00,
            "sample_values": [450.23, 512.67, ..., 523.89]  # 100 values
        },
        # ... more features
    ],
    "current_agent": "FeatureSimulator"
}
```

**Data Transformations**:
- Feature definitions → Random samples (numpy arrays)
- Numpy arrays → Statistical measures
- Arrays → Python lists
- Lists → Pydantic models

**Latency**: 0.5-1 second (numpy computations)

---

### Stage 5: Validator Agent

**Input State Fields Used**:
- `selected_features`
- `simulated_features`

**Processing Steps**:

1. **Validation Checks**:
   ```python
   issues = []
   warnings = []

   # Check 1: Feature count
   if len(simulated_features) == 0:
       issues.append("No features simulated")

   # Check 2: Distribution validity
   for feature in simulated_features:
       if feature.mean_value <= 0:
           issues.append(f"{feature.name}: Invalid mean")

       cv = feature.std_dev / feature.mean_value
       if cv > 2.0:
           warnings.append(f"{feature.name}: High variance (CV={cv:.2f})")

   # Check 3: Sample count
   for feature in simulated_features:
       if len(feature.sample_values) < 10:
           issues.append(f"{feature.name}: Insufficient samples")
   ```

2. **Quality Score Calculation**:
   ```python
   base_score = 1.0
   deductions = 0.0

   if len(issues) > 0:
       deductions += 0.3
   if len(warnings) > 0:
       deductions += 0.1 * len(warnings)

   quality_score = max(0.0, base_score - deductions)
   is_valid = quality_score >= 0.70 and len(issues) == 0
   ```

**Output State Update**:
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

**Latency**: 0.1-0.3 seconds

---

### Stage 6: Reporter Agent

**Input State Fields Used**:
- All fields (request, data_summary, selected_features, simulated_features, validation)
- `start_time` (for execution time calculation)

**Processing Steps**:

1. **Execution Time Calculation**:
   ```python
   execution_time = (datetime.now() - state.start_time).total_seconds()
   ```

2. **Metadata Assembly**:
   ```python
   metadata = {
       "workflow_version": "1.0.0",
       "agents_executed": [
           "DataProcessor",
           "FeatureSelector",
           "FeatureSimulator",
           "Validator",
           "Reporter"
       ],
       "human_approval_required": state.human_approval_required,
       "human_approved": state.human_approved,
       "errors_encountered": len(state.errors)
   }
   ```

3. **Report Creation**:
   ```python
   report = FeatureEngineeringReport(
       request=state.request,
       data_summary=state.data_summary,
       selected_features=state.selected_features,
       simulated_features=state.simulated_features,
       validation=state.validation,
       execution_time_seconds=execution_time,
       metadata=metadata
   )
   ```

4. **Feature Pack Generation**:
   ```python
   markdown_content = _build_feature_pack_markdown(state, report)
   filepath = Path("feature_packs") / f"feature_pack_{market}_{timestamp}.md"
   filepath.write_text(markdown_content)
   ```

**Output State Update**:
```python
{
    "report": FeatureEngineeringReport,
    "current_agent": "Reporter"
}
```

**Side Effects**:
- **File Creation**: `feature_packs/feature_pack_US_20241118_120530.md`
- **File Size**: ~10-20 KB markdown file

**Latency**: 0.5-1 second

---

### Stage 7: API Response

**Process**:
```python
final_state = await workflow.execute(initial_state)
return final_state.report
```

**Response Transformation**:
1. Pydantic model → Python dict (`.model_dump()`)
2. Python dict → JSON (FastAPI automatic)
3. JSON → HTTP response

**Response Size**: ~5-10 KB JSON

**Total End-to-End Time**: 15-25 seconds

---

## Data Size Evolution

```mermaid
graph LR
    A[API Request<br/>~500 bytes] --> B[DB Query<br/>10k rows]
    B --> C[Data Summary<br/>~500 bytes]
    C --> D[LLM Call<br/>1KB prompt]
    D --> E[Features<br/>~2KB]
    E --> F[Simulation<br/>~50KB]
    F --> G[Validation<br/>~1KB]
    G --> H[Report<br/>~5KB JSON]
    H --> I[Feature Pack<br/>~15KB MD]

    style A fill:#E3F2FD
    style B fill:#FFF3E0
    style C fill:#C5E1A5
    style H fill:#C8E6C9
    style I fill:#FFCCBC
```

## State Management

### State Updates

Agents return **partial state updates** (not full state):

```python
# Agent returns only changes
return {
    "data_summary": new_data_summary,
    "current_agent": self.name
}

# LangGraph merges into full state
new_state = WorkflowState(**{
    **old_state.model_dump(),  # Existing state
    **updates                   # New updates
})
```

### State Size Progression

| Stage | State Fields Populated | Approx Size |
|-------|------------------------|-------------|
| Initial | `request`, `start_time` | 500 bytes |
| After DP | + `data_summary` | 1 KB |
| After FS | + `selected_features` | 3 KB |
| After SIM | + `simulated_features` | 53 KB |
| After VAL | + `validation` | 54 KB |
| After REP | + `report` | 59 KB |

**Peak Memory**: ~60 KB per workflow execution

---

## Data Validation Points

```mermaid
graph TB
    Input[API Input] -->|Pydantic| V1{Valid?}
    V1 -->|No| E1[400 Error]
    V1 -->|Yes| Route{BigQuery?}

    Route -->|No| DP_PG[PostgreSQL<br/>Data Processor]
    Route -->|Yes| QO[Query Optimizer]

    QO -->|Phase 1| V2{Pre-processing<br/>Valid?}
    V2 -->|No| E2[400 Error:<br/>Date range/Future dates]
    V2 -->|Yes| V3{Threshold<br/>OK?}
    V3 -->|No| E3[400 Error:<br/>10 TB exceeded]
    V3 -->|Yes| DP_BQ[BigQuery Data Processor<br/>with Phase 2 Validation]

    DP_BQ -->|Per-Chunk| V4{Chunk<br/>Valid?}
    V4 -->|No| E4[500 Error:<br/>NULL/Duplicates]
    V4 -->|Yes| Merge[Merge Chunks]

    DP_PG -->|Check| V5{Data exists?}
    V5 -->|No| E5[500 Error:<br/>No data found]
    V5 -->|Yes| FS[Feature Selector]

    Merge --> FS

    FS -->|Parse| V6{Valid JSON?}
    V6 -->|No| E6[500 Error:<br/>LLM parse error]
    V6 -->|Yes| SIM[Feature Simulator]

    SIM --> VAL[Validator]
    VAL -->|Validate| V7{Quality OK?}
    V7 -->|No| E7[500 Error:<br/>Low quality]
    V7 -->|Yes| REP[Reporter]

    REP --> Output[API Response]

    style V1 fill:#FFE082
    style V2 fill:#81C784
    style V3 fill:#81C784
    style V4 fill:#64B5F6
    style V5 fill:#FFE082
    style V6 fill:#FFE082
    style V7 fill:#FFE082
    style E1 fill:#EF9A9A
    style E2 fill:#FFAB91
    style E3 fill:#FFAB91
    style E4 fill:#90CAF9
    style E5 fill:#EF9A9A
    style E6 fill:#EF9A9A
    style E7 fill:#EF9A9A
    style QO fill:#FF6F00,color:#fff
    style DP_BQ fill:#64B5F6,color:#fff
```

**Validation Stages**:
1. **Pydantic**: API input schema validation (400 error)
2. **Phase 1** (BigQuery): Pre-processing validation (400 error, zero-cost)
3. **Threshold Check** (BigQuery): Fail-fast on 10 TB limit (400 error)
4. **Phase 2** (BigQuery): Per-chunk validation (500 error, early termination)
5. **Data Existence**: PostgreSQL/BigQuery data availability check
6. **LLM Parse**: Feature selection JSON parsing
7. **Quality**: Feature quality and statistical validation

## Error Propagation

**Error Accumulation**:
```python
# Errors accumulate in state
if error_occurred:
    return {
        "errors": [f"{self.name} error: {str(e)}"],
        "current_agent": self.name
    }
```

**Error Checking**:
```python
# After workflow completes
if final_state.errors:
    raise HTTPException(
        status_code=500,
        detail={
            "message": "Workflow encountered errors",
            "errors": final_state.errors
        }
    )
```

---

## Performance Bottlenecks

### PostgreSQL Path (Simple)

| Stage | Avg Time | % of Total | Bottleneck |
|-------|----------|-----------|------------|
| Data Processor | 1-3s | 10-15% | Database query |
| Feature Selector | 5-15s | 60-70% | **LLM API call** |
| Feature Simulator | 0.5-1s | 3-5% | Numpy computation |
| Validator | 0.1-0.3s | 1-2% | Simple logic |
| Reporter | 0.5-1s | 3-5% | File I/O |
| **Total** | **15-25s** | **100%** | LLM dominates |

### BigQuery Path (Optimized)

| Stage | Avg Time | % of Total | Bottleneck | Notes |
|-------|----------|-----------|------------|-------|
| Query Optimizer | 5-10s | 5-10% | Sample + profiling | Phase 1 validation < 1ms |
| Data Processor | 30-60s | 30-40% | **Parallel chunks** | Phase 2 validation < 5% overhead |
| Feature Selector | 5-15s | 15-25% | LLM API call | Same as PostgreSQL |
| Feature Simulator | 0.5-1s | 1-2% | Numpy computation | Same as PostgreSQL |
| Validator | 0.1-0.3s | < 1% | Simple logic | Same as PostgreSQL |
| Reporter | 0.5-1s | 1-2% | File I/O | Includes validation details |
| **Total** | **85-120s** | **100%** | Parallel chunks | 80% faster than sequential |

**Validation Impact**:
- **Phase 1**: < 1ms overhead (negligible)
- **Phase 2**: < 5% query time overhead (window functions)
- **Cost Savings**: 70-90% on invalid data (early termination)

**Optimization Opportunities**:
1. **Cache LLM responses** (Redis) - Save 5-15s on repeated queries
2. **Parallel feature simulation** - Save 0.3-0.5s
3. **Database query optimization** - Save 0.5-1s
4. **Increase chunk concurrency** - 10 → 20 parallel (if rate limits allow)

---

## Related Documentation

- [System Architecture](./system-architecture.md) - Overall flow
- [Agents](./agents.md) - Detailed agent logic
- [API](./api.md) - API request/response

---

*Part of the AI Feature Engineering Architecture Documentation*
