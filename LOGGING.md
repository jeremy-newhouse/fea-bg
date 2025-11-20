# Logging Documentation

**Version**: 1.0.0
**Last Updated**: 2025-01-19
**Status**: Active

## Table of Contents

- [Overview](#overview)
- [Configuration](#configuration)
- [Log Format Specification](#log-format-specification)
- [Agent Logging Examples](#agent-logging-examples)
- [Workflow Orchestration Logs](#workflow-orchestration-logs)
- [Debugging Guide](#debugging-guide)
- [Performance Considerations](#performance-considerations)
- [Best Practices](#best-practices)

---

## Overview

The AI Feature Engineering implements a comprehensive, production-ready logging system with:

- **Consistent Formatting**: All logs use timestamped format `[HH:MM:SS] [AgentName] Message`
- **Status Symbols**: Visual indicators (→, ✓, ❌, ⚠️) for quick scanning
- **Configurable Verbosity**: Three levels (WARNING, INFO, DEBUG) for different environments
- **Number Formatting**: Thousand separators for readability (10,000 not 10000)
- **Progress Tracking**: Real-time updates for long-running operations
- **Structured Output**: Header/footer banners with completion summaries

### Key Features

✅ **Production-Ready**: WARNING level provides minimal, actionable output
✅ **Developer-Friendly**: INFO level adds progress indicators
✅ **Debug-Capable**: DEBUG level enables full trace with SQL queries
✅ **Performance-Conscious**: Optimized for low overhead
✅ **Consistent**: All 10 agents follow the same logging patterns

---

## Configuration

### Environment Variable

Logging is controlled by the `LOG_LEVEL` environment variable in `.env`:

```bash
LOG_LEVEL=WARNING  # Default: Production-ready
```

### Log Levels

#### WARNING (Default - Production)

**Purpose**: Minimal output for production environments

**Includes**:
- Workflow start/completion banners with configuration
- Agent execution start/completion summaries
- Key metrics (row counts, duration, quality scores)
- Errors and warnings only
- Final results

**Excludes**:
- Progress indicators during execution
- Intermediate results
- SQLAlchemy query logs

**Example Output**:
```
[08:53:44] ================================================================
[08:53:44] WORKFLOW EXECUTION STARTED
[08:53:44] ================================================================
[08:53:44]   Market: MX
[08:53:44]   Driver Set: bigquery_mx_prod (type: bigquery)
[08:53:44]   Thread ID: mx_20250119_085344_a1b2c3
[08:53:44] ----------------------------------------------------------------

[08:53:45] [BigQueryQueryOptimizer] ============================================================
[08:53:45] [BigQueryQueryOptimizer] STARTING: BigQuery Query Optimization | Market: MX
[08:53:45] [BigQueryQueryOptimizer] ============================================================
[08:53:45] [BigQueryQueryOptimizer] ============================================================
[08:53:45] [BigQueryQueryOptimizer] COMPLETE: Query Optimization
[08:53:45] [BigQueryQueryOptimizer]   Total Chunks: 50
[08:53:45] [BigQueryQueryOptimizer] ============================================================

[08:54:35] ================================================================
[08:54:35] WORKFLOW EXECUTION COMPLETE
[08:54:35] ================================================================
[08:54:35]   Total Duration: 51.2s
[08:54:35]   Total Rows Processed: 248,768
[08:54:35] ================================================================
```

**Log Volume**: ~100-200 lines per workflow execution

---

#### INFO (Development)

**Purpose**: Moderate detail for development and monitoring

**Includes**:
- All WARNING-level output
- Progress indicators (chunk execution, batch inserts)
- Intermediate results
- Phase transitions

**Excludes**:
- SQLAlchemy query logs
- Detailed state transitions

**Example Output**:
```
[08:53:47] [BigQueryDataProcessor] → Execution Mode: OPTIMIZED (Parallel Chunks)
[08:53:47] [BigQueryDataProcessor]   Total Chunks: 249
[08:53:47] [BigQueryDataProcessor]   Chunk 1/249 complete | chunk_0 | 1,024 rows | Status: completed
[08:53:48] [BigQueryDataProcessor]   Chunk 2/249 complete | chunk_1 | 1,024 rows | Status: completed
[08:53:49] [BigQueryDataProcessor]   Chunk 3/249 complete | chunk_2 | 1,024 rows | Status: completed
...
[08:54:10] [BigQueryDataProcessor]   Chunk 249/249 complete | chunk_248 | 768 rows | Status: completed
```

**Log Volume**: ~500-1000 lines per workflow execution (5-10x more than WARNING)

---

#### DEBUG (Troubleshooting)

**Purpose**: Full verbosity for debugging and troubleshooting

**Includes**:
- All INFO-level output
- SQLAlchemy query logs (full SQL with parameters)
- Detailed state transitions
- All function calls and returns
- Configuration details

**Example Output**:
```
[08:53:45] [BigQueryQueryOptimizer] → Executing sample query
[08:53:45] DEBUG:sqlalchemy.engine:SELECT t.id, t.amount, t.transaction_date
FROM transactions t
JOIN markets m ON t.market_id = m.id
WHERE m.code = 'MX'
LIMIT 10000
[08:53:45] DEBUG:sqlalchemy.engine:Parameters: {'market_code': 'MX'}
[08:53:45] [BigQueryQueryOptimizer] ✓ Sample query returned 10,000 rows
```

**Log Volume**: ~2000-5000 lines per workflow execution (20-50x more than WARNING)

**Warning**: DEBUG level significantly increases log volume and may impact performance in high-throughput scenarios.

---

## Log Format Specification

### Timestamp Format

All logs include a timestamp in `[HH:MM:SS]` format:

```
[08:53:45] [AgentName] Message
```

- **24-hour format**
- **Zero-padded hours/minutes/seconds**
- **No date component** (use log file timestamps for date)

### Agent Name Prefix

All agent logs include the agent name:

```
[08:53:45] [BigQueryDataProcessor] Message
```

**Agent Names**:
- `BigQueryQueryOptimizer`
- `BigQueryDataProcessor`
- `BigQueryFeatureMaterializer`
- `BigQueryReporter`
- `PostgresDataProcessor`
- `PostgresFeatureMaterializer`
- `PostgresReporter`
- `FeatureSelector`
- `FeatureSimulator`
- `Validator`

### Status Symbols

Visual indicators for quick log scanning:

| Symbol | Meaning | Usage |
|--------|---------|-------|
| `→` | In progress | Operation starting or executing |
| `✓` | Success | Operation completed successfully |
| `❌` | Error | Operation failed |
| `⚠️` | Warning | Potential issue or attention needed |

**Examples**:
```
[08:53:45] [Agent] → Starting data processing
[08:53:46] [Agent] ✓ Data processing complete
[08:53:47] [Agent] ❌ Error: Connection failed
[08:53:48] [Agent] ⚠️ Warning: High variance detected
```

### Number Formatting

All numeric values use thousand separators:

| Correct | Incorrect |
|---------|-----------|
| `10,000 rows` | `10000 rows` |
| `248,768` | `248768` |
| `1.2 GB` | `1200000000` |
| `50 chunks` | `50 chunks` ✓ |

**Implementation**:
```python
f"{row_count:,} rows"  # 248,768 rows
f"{bytes_scanned / 1e9:.1f} GB"  # 1.2 GB
```

### Banner Formatting

Agent start/completion banners use 60-character separators:

```
============================================================  (60 chars)
```

**Header Banner**:
```
[08:53:45] [Agent] ============================================================
[08:53:45] [Agent] STARTING: Agent Name | Context
[08:53:45] [Agent] ============================================================
```

**Footer Banner**:
```
[08:53:45] [Agent] ============================================================
[08:53:45] [Agent] COMPLETE: Agent Name
[08:53:45] [Agent]   Metric 1: Value
[08:53:45] [Agent]   Metric 2: Value
[08:53:45] [Agent] ============================================================
```

---

## Agent Logging Examples

### BigQuery Query Optimizer

**Full execution log** (WARNING level):

```
[08:53:44] [BigQueryQueryOptimizer] ============================================================
[08:53:44] [BigQueryQueryOptimizer] STARTING: BigQuery Query Optimization | Market: MX
[08:53:44] [BigQueryQueryOptimizer] ============================================================
[08:53:44] [BigQueryQueryOptimizer] → Phase 1: Pre-processing validation
[08:53:44] [BigQueryQueryOptimizer] ✓ Date range validation passed
[08:53:44] [BigQueryQueryOptimizer] ✓ Market code validation passed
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
[08:53:45] [BigQueryQueryOptimizer]   Estimated Rows: 5,000,000
[08:53:45] [BigQueryQueryOptimizer]   Duration: 1.2s
[08:53:45] [BigQueryQueryOptimizer] ============================================================
```

### BigQuery Data Processor (Optimized Path)

**Full execution log** (INFO level for progress):

```
[08:53:45] [BigQueryDataProcessor] ============================================================
[08:53:45] [BigQueryDataProcessor] STARTING: BigQuery Data Processing | Market: MX
[08:53:45] [BigQueryDataProcessor] ============================================================
[08:53:46] [BigQueryDataProcessor] → Execution Mode: OPTIMIZED (Parallel Chunks)
[08:53:46] [BigQueryDataProcessor]   Total Chunks: 249
[08:53:46] [BigQueryDataProcessor]   Max Parallel: 10
[08:53:47] [BigQueryDataProcessor] → Executing chunks in parallel
[08:53:47] [BigQueryDataProcessor]   Chunk 1/249 complete | chunk_0 | 1,024 rows | Status: completed
[08:53:48] [BigQueryDataProcessor]   Chunk 2/249 complete | chunk_1 | 1,024 rows | Status: completed
[08:53:49] [BigQueryDataProcessor]   Chunk 3/249 complete | chunk_2 | 1,024 rows | Status: completed
...
[08:54:10] [BigQueryDataProcessor]   Chunk 249/249 complete | chunk_248 | 768 rows | Status: completed
[08:54:10] [BigQueryDataProcessor] ✓ All chunks executed successfully
[08:54:10] [BigQueryDataProcessor] → Writing results to temp table
[08:54:11] [BigQueryDataProcessor]   Temp Table: temp_raw_data_mx_20250119_085344
[08:54:12] [BigQueryDataProcessor] ✓ Temp table created with 248,768 rows
[08:54:12] [BigQueryDataProcessor] ============================================================
[08:54:12] [BigQueryDataProcessor] COMPLETE: Optimized Path Processing
[08:54:12] [BigQueryDataProcessor]   Rows Processed: 248,768
[08:54:12] [BigQueryDataProcessor]   Temp Table: temp_raw_data_mx_20250119_085344
[08:54:12] [BigQueryDataProcessor]   Duration: 25.4s
[08:54:12] [BigQueryDataProcessor] ============================================================
```

### Feature Selector (LLM Agent)

**Full execution log** (WARNING level):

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

### BigQuery Feature Materializer

**Full execution log** (INFO level for batch progress):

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
[08:54:21] [BigQueryFeatureMaterializer]   Writing batch 25/25 (8,768 rows)
[08:54:21] [BigQueryFeatureMaterializer] ✓ Feature table created: fp_mx_20250119_085344
[08:54:21] [BigQueryFeatureMaterializer] ============================================================
[08:54:21] [BigQueryFeatureMaterializer] COMPLETE: Feature Materialization
[08:54:21] [BigQueryFeatureMaterializer]   Table Name: fp_mx_20250119_085344
[08:54:21] [BigQueryFeatureMaterializer]   Rows Written: 248,768
[08:54:21] [BigQueryFeatureMaterializer]   Duration: 6.2s
[08:54:21] [BigQueryFeatureMaterializer] ============================================================
```

### Validator Agent

**Full execution log** (WARNING level):

```
[08:54:25] [Validator] ============================================================
[08:54:25] [Validator] STARTING: Feature Validation
[08:54:25] [Validator] ============================================================
[08:54:25] [Validator] → Validating 5 simulated features
[08:54:25] [Validator] ✓ Feature count validation passed
[08:54:25] [Validator] ✓ Distribution validation passed
[08:54:25] [Validator] ✓ Statistical checks passed
[08:54:25] [Validator] ⚠️ Warning: High variance in feature 'transaction_amount'
[08:54:25] [Validator] ============================================================
[08:54:25] [Validator] COMPLETE: Feature Validation
[08:54:25] [Validator]   Quality Score: 0.92
[08:54:25] [Validator]   Is Valid: Yes
[08:54:25] [Validator]   Warnings: 1
[08:54:25] [Validator]   Duration: 0.3s
[08:54:25] [Validator] ============================================================
```

### Reporter Agent

**Full execution log** (WARNING level):

```
[08:54:26] [Reporter] ============================================================
[08:54:26] [Reporter] STARTING: Report Generation
[08:54:26] [Reporter] ============================================================
[08:54:26] [Reporter] → Building feature engineering report
[08:54:26] [Reporter] → Generating feature pack markdown
[08:54:26] [Reporter] ✓ Feature pack saved: feature_packs/feature_pack_MX_20250119.md
[08:54:26] [Reporter] → Publishing to feature store
[08:54:27] [Reporter] ✓ Feature pack published: fp_mx_20250119_v1
[08:54:27] [Reporter] ============================================================
[08:54:27] [Reporter] COMPLETE: Report Generation
[08:54:27] [Reporter]   Feature Pack: fp_mx_20250119_v1
[08:54:27] [Reporter]   Features: 5
[08:54:27] [Reporter]   Quality Score: 0.92
[08:54:27] [Reporter]   Duration: 1.1s
[08:54:27] [Reporter] ============================================================
```

---

## Workflow Orchestration Logs

### Workflow Start Banner

```
[08:53:44] ================================================================
[08:53:44] WORKFLOW EXECUTION STARTED
[08:53:44] ================================================================
[08:53:44]   Market: MX
[08:53:44]   Driver Set: bigquery_mx_prod (type: bigquery)
[08:53:44]   Date Range: 2024-01-01 to 2024-12-31
[08:53:44]   Max Features: 5
[08:53:44]   Thread ID: mx_20250119_085344_a1b2c3
[08:53:44] ----------------------------------------------------------------
```

### Node Execution Progress

```
[08:53:44] → Executing node: bigquery_query_optimizer (elapsed: 0.0s)
[08:53:45] → Executing node: bigquery_data_processor (elapsed: 1.2s)
[08:54:12] → Executing node: feature_selector (elapsed: 26.5s)
[08:54:24] → Executing node: feature_simulator (elapsed: 38.8s)
[08:54:25] → Executing node: validator (elapsed: 39.1s)
[08:54:25] → Executing node: bigquery_feature_materializer (elapsed: 39.4s)
[08:54:27] → Executing node: bigquery_reporter (elapsed: 45.6s)
```

### Workflow Completion Banner

```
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

---

## Debugging Guide

### Enable Verbose Logging

**Temporary (Single Run)**:
```bash
LOG_LEVEL=DEBUG python run.py
```

**Temporary (uvicorn)**:
```bash
LOG_LEVEL=DEBUG uvicorn app.main:app --reload
```

**Permanent (in .env file)**:
```bash
# Edit .env
LOG_LEVEL=DEBUG
```

### Filter Logs by Agent

**View specific agent logs**:
```bash
python run.py 2>&1 | grep "\[BigQueryDataProcessor\]"
```

**View multiple agents**:
```bash
python run.py 2>&1 | grep -E "\[BigQueryDataProcessor\]|\[FeatureSelector\]"
```

### Monitor Operation Status

**In-progress operations**:
```bash
python run.py 2>&1 | grep "→"
```

**Successful completions**:
```bash
python run.py 2>&1 | grep "✓"
```

**Errors**:
```bash
python run.py 2>&1 | grep "❌"
```

**Warnings**:
```bash
python run.py 2>&1 | grep "⚠️"
```

### View SQLAlchemy Queries

**Enable query logging**:
```bash
LOG_LEVEL=DEBUG python run.py
```

**Filter SQL queries only**:
```bash
LOG_LEVEL=DEBUG python run.py 2>&1 | grep "sqlalchemy"
```

### Save Logs to File

**Save all output**:
```bash
python run.py > workflow.log 2>&1
```

**Save with timestamps**:
```bash
python run.py 2>&1 | tee workflow_$(date +%Y%m%d_%H%M%S).log
```

### Analyze Execution Time

**Extract timing information**:
```bash
python run.py 2>&1 | grep "Duration:"
```

**Example output**:
```
[08:53:45] [BigQueryQueryOptimizer]   Duration: 1.2s
[08:54:12] [BigQueryDataProcessor]   Duration: 25.4s
[08:54:24] [FeatureSelector]   Duration: 12.3s
[08:54:25] [FeatureSimulator]   Duration: 0.8s
[08:54:25] [Validator]   Duration: 0.3s
[08:54:27] [BigQueryFeatureMaterializer]   Duration: 6.2s
[08:54:27] [Reporter]   Duration: 1.1s
[08:54:35]   Total Duration: 51.2s
```

### Common Debugging Scenarios

#### Scenario 1: Workflow Hanging

**Symptoms**: No progress updates for extended period

**Debugging**:
```bash
# Enable DEBUG to see detailed state transitions
LOG_LEVEL=DEBUG python run.py 2>&1 | grep -E "→|✓|❌"
```

**Look for**:
- Last successful operation
- Missing completion marker (✓)
- LLM API calls (may timeout)

#### Scenario 2: Query Performance Issues

**Symptoms**: BigQuery agents taking too long

**Debugging**:
```bash
# Enable DEBUG to see SQL queries
LOG_LEVEL=DEBUG python run.py 2>&1 | grep -A5 "SELECT"
```

**Look for**:
- Missing WHERE clauses
- Full table scans
- Large result sets

#### Scenario 3: Data Quality Failures

**Symptoms**: Validation errors or chunk failures

**Debugging**:
```bash
# View all warnings and errors
python run.py 2>&1 | grep -E "⚠️|❌"
```

**Look for**:
- Validation threshold violations
- Null percentage warnings
- Duplicate key warnings

#### Scenario 4: Configuration Issues

**Symptoms**: Errors at workflow start

**Debugging**:
```bash
# View workflow configuration
python run.py 2>&1 | head -20
```

**Look for**:
- Driver set configuration
- Environment variable issues
- Missing credentials

---

## Performance Considerations

### Log Volume Impact

| Level | Lines/Workflow | Overhead | Production Use |
|-------|---------------|----------|----------------|
| WARNING | ~100-200 | Minimal (< 1%) | ✅ Recommended |
| INFO | ~500-1000 | Low (< 5%) | ✅ OK for staging |
| DEBUG | ~2000-5000 | Moderate (10-20%) | ❌ Development only |

### Why WARNING is Default

1. **Reduced I/O**: 80-90% less log volume
2. **Faster Execution**: Minimal overhead from logging calls
3. **Cleaner Output**: Only essential information
4. **Production-Ready**: Focuses on actionable information

### When to Use Each Level

| Use Case | Recommended Level |
|----------|------------------|
| Production deployment | WARNING |
| Staging environment | INFO |
| Development | INFO |
| Debugging workflow issues | DEBUG |
| Analyzing query performance | DEBUG |
| CI/CD pipelines | WARNING |
| Performance testing | WARNING |

### SQLAlchemy Query Logging

**Performance Impact**:
- DEBUG level enables SQLAlchemy query logging
- Each query logs 2-10 lines (query + parameters)
- Can significantly increase log volume for data-intensive operations

**When to Enable**:
- Debugging slow queries
- Analyzing query patterns
- Optimizing database access

**When to Disable**:
- Production environments
- Performance testing
- High-throughput scenarios

---

## Best Practices

### For Developers

1. **Use INFO for development**:
   ```bash
   LOG_LEVEL=INFO  # in .env
   ```

2. **Enable DEBUG only when needed**:
   ```bash
   LOG_LEVEL=DEBUG python run.py  # one-time debugging
   ```

3. **Filter logs by agent**:
   ```bash
   python run.py 2>&1 | grep "\[AgentName\]"
   ```

4. **Save logs for later analysis**:
   ```bash
   python run.py 2>&1 | tee logs/workflow_$(date +%Y%m%d_%H%M%S).log
   ```

### For Operations

1. **Use WARNING in production**:
   ```bash
   LOG_LEVEL=WARNING  # in production .env
   ```

2. **Monitor for errors**:
   ```bash
   python run.py 2>&1 | grep "❌"
   ```

3. **Track workflow duration**:
   ```bash
   python run.py 2>&1 | grep "Total Duration"
   ```

4. **Archive logs regularly**:
   ```bash
   # Rotate logs daily
   python run.py >> logs/workflow_$(date +%Y%m%d).log 2>&1
   ```

### For Troubleshooting

1. **Start with WARNING**, check completion banners
2. **Escalate to INFO** if progress unclear
3. **Use DEBUG** for detailed analysis
4. **Filter by status symbols** (→, ✓, ❌, ⚠️)
5. **Save logs** for comparison across runs

---

## Related Documentation

- [CLAUDE.md](./CLAUDE.md) - Main developer guide with logging overview
- [architecture/agents.md](./architecture/agents.md) - Agent architecture and logging patterns
- [README.md](./README.md) - Project overview

---

*Part of the AI Feature Engineering Documentation*
