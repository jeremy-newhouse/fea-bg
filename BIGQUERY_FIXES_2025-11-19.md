# BigQuery Integration Fixes - November 19, 2025

This document summarizes the fixes and improvements made to enable full BigQuery support in the feature engineering workflow.

## Issues Fixed

### 1. Data Generation Script Dataset Configuration
**File**: `scripts/generate_data.py`
**Line**: 666-668
**Issue**: Script hardcoded dataset to `"public"` instead of using driver set's `schema_name` configuration
**Fix**: Changed to read dataset from `driver_set.schema_name`

```python
# Before
dataset_id = f"{database_name}.public"

# After
dataset_name = driver_set.schema_name
dataset_id = f"{database_name}.{dataset_name}"
```

**Impact**: BigQuery driver sets now correctly use their configured dataset instead of always writing to "public"

### 2. Invalid Log Method Parameters
**Files**:
- `app/agents/bigquery_data_processor.py:225`
- `app/agents/bigquery_feature_materializer.py:217`
- `app/agents/bigquery_reporter.py:237,304`

**Issue**: Calling `self.log()` with `level="error"` parameter, but BaseAgent.log() doesn't accept a level parameter
**Fix**: Removed `level` parameter and added ❌ emoji prefix for error messages

```python
# Before
self.log(f"Error processing BigQuery data: {e}", level="error")

# After
self.log(f"❌ Error processing BigQuery data: {e}")
```

**Impact**: Eliminates `TypeError: log() got an unexpected keyword argument 'level'` errors

### 3. BigQueryClientManager Invalid Settings References
**File**: `app/core/bigquery_client.py`
**Lines**: 50-52
**Issue**: Referenced non-existent settings fields (`bigquery_project_id`, `bigquery_dataset`, `bigquery_credentials_path`)
**Fix**: Removed fallback to non-existent settings, made parameters optional without defaults

```python
# Before
self.project_id = project_id or settings.bigquery_project_id
self.dataset = dataset or settings.bigquery_dataset
self.credentials_path = credentials_path or settings.bigquery_credentials_path

# After
self.project_id = project_id
self.dataset = dataset
self.credentials_path = credentials_path
```

**Impact**: Client now accepts explicit parameters from driver sets without trying to access non-existent config

### 4. BigQuery Credentials Configuration
**File**: `.env`
**Issue**: API key incorrectly configured as `FEATURE_STORE_BIGQUERY_CREDENTIALS` (BigQuery Python client doesn't support API keys)
**Fix**: Removed API key, documented that field should be empty for ADC or contain service account JSON path

```bash
# Before
FEATURE_STORE_BIGQUERY_CREDENTIALS=AIzaSyADrWsFTV-_cI3dDLX7z0WMvG1HlBEgUFA

# After
# FEATURE_STORE_BIGQUERY_CREDENTIALS=  # Leave empty to use application default credentials
# To use service account: FEATURE_STORE_BIGQUERY_CREDENTIALS=/path/to/service-account.json
# To use ADC: Run "gcloud auth application-default login" first
```

**Impact**: BigQuery client now uses application default credentials instead of trying to treat API key as file path

### 5. JSON Serialization of Decimal and Datetime
**File**: `app/agents/bigquery_feature_materializer.py`
**Lines**: 180-193
**Issue**: Decimal and datetime objects can't be JSON serialized when inserting into BigQuery
**Fix**: Added conversion loop to convert Decimals to float and datetimes to ISO format strings

```python
from decimal import Decimal
from datetime import datetime as dt

current_time = datetime.utcnow().isoformat()
for row in rows:
    # Convert all Decimal and datetime values for JSON serialization
    for key, value in row.items():
        if isinstance(value, Decimal):
            row[key] = float(value)
        elif isinstance(value, dt):
            row[key] = value.isoformat()
    row["created_at"] = current_time
```

**Impact**: Feature materialization now successfully inserts data into BigQuery tables

## Documentation Updates

### 1. CLAUDE.md
- Added "Multi-Backend Support" to Production Features section
- Removed "PostgreSQL only (not BigQuery)" from POC Limitations section

### 2. .env.example
- Updated `FEATURE_STORE_BIGQUERY_CREDENTIALS` with proper documentation
- Added warning that API keys are not supported
- Included instructions for ADC and service account authentication

### 3. docs/GENERATE_DATA_USAGE.md
- Updated dataset configuration explanation (line 87)
- Changed connection-string description from "API key" to "service account JSON path" (line 97)
- Updated BigQuery Path workflow description (line 115)
- Fixed example output to show correct dataset format (lines 192, 221)

## Testing Results

Successfully tested BigQuery workflow end-to-end:

```bash
curl -X POST "http://localhost:8000/api/v1/feature-engineering/" \
  -H "Content-Type: application/json" \
  -d '{
    "driver_set_name": "bigquery_default",
    "market": "MX",
    "start_date": "2024-01-01T00:00:00",
    "end_date": "2024-12-31T23:59:59",
    "max_features": 5
  }'
```

**Results**:
- ✅ 13 transactions fetched from BigQuery
- ✅ 5 features selected (risk_score, amount, payment_method, transaction_date, status)
- ✅ Features simulated with statistical distributions
- ✅ Validation passed (quality score: 1.0)
- ✅ Features materialized to BigQuery feature store
- ✅ Feature pack published to BigQuery
- ✅ Execution time: 23 seconds
- ✅ No errors encountered

## Architecture Changes

### Agent Naming Convention
The PostgreSQL agents were renamed to match BigQuery naming pattern:
- `data_processor.py` → `postgres_data_processor.py` (class: `PostgresDataProcessorAgent`)
- `feature_materializer.py` → `postgres_feature_materializer.py` (class: `PostgresFeatureMaterializerAgent`)
- `reporter.py` → `postgres_reporter.py` (class: `PostgresReporterAgent`)

### Conditional Routing
The workflow uses conditional routing based on `driver_set.type`:
- Data processor: Routes to `bigquery_data_processor` or `postgres_data_processor`
- Feature materializer: Routes to `bigquery_feature_materializer` or `postgres_feature_materializer`
- Reporter: Routes to `bigquery_reporter` or `postgres_reporter`

Routing functions in `app/graph/workflow.py`:
- `_route_to_data_processor()`
- `_route_to_materializer()`
- `_route_to_reporter()`

## Prerequisites for BigQuery Support

### Required Python Package
```bash
pip install google-cloud-bigquery
```

### Authentication (choose one)
```bash
# Option 1: Application Default Credentials (recommended for development)
gcloud auth application-default login

# Option 2: Service Account JSON
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account-key.json"
```

### Configuration
1. Create driver set with `type="bigquery"`
2. Set `database_name` to GCP project ID
3. Set `schema_name` to BigQuery dataset name
4. Set `connection_string` to service account JSON path (or leave empty for ADC)

## Known Limitations

- BigQuery API keys are **not supported** by the Python client library
- Must use OAuth2 credentials (ADC or service account JSON)
- Feature store and data source share same project (can be different datasets)
- Application default credentials may show quota warnings (can be ignored for development)

## Files Changed

1. `scripts/generate_data.py` - Dataset configuration fix
2. `app/core/bigquery_client.py` - Removed invalid settings references
3. `app/agents/bigquery_data_processor.py` - Removed invalid log parameter
4. `app/agents/bigquery_feature_materializer.py` - Removed invalid log parameter, added JSON serialization
5. `app/agents/bigquery_reporter.py` - Removed invalid log parameter
6. `.env` - Fixed BigQuery credentials configuration
7. `.env.example` - Updated documentation
8. `CLAUDE.md` - Updated features and limitations
9. `docs/GENERATE_DATA_USAGE.md` - Updated BigQuery documentation

## Contributors

- AI Assistant (Claude) - Implementation and testing
- User - Issue identification and verification
