# Data Generation Script Usage

The `scripts/generate_data.py` script now supports both **PostgreSQL** and **BigQuery** backends for generating synthetic transaction data.

## Prerequisites

### For PostgreSQL
```bash
# No additional dependencies needed (already included in project)
# Just ensure PostgreSQL is running:
make db-up
```

### For BigQuery
```bash
# Install BigQuery client library
pip install google-cloud-bigquery

# IMPORTANT: BigQuery Python client does NOT support API keys
# You must use one of these authentication methods:

# Option 1: Use Application Default Credentials (recommended for development)
gcloud auth application-default login

# Option 2: Use Service Account JSON file
# Download service account key from GCP Console, then:
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account-key.json"
```

**Note**: API keys are NOT supported by the BigQuery Python client library. You must use OAuth2 credentials.

## Usage

### PostgreSQL (Default)

Generate data for PostgreSQL database:

```bash
# Using defaults (postgres_default driver set)
python scripts/generate_data.py

# With custom parameters
python scripts/generate_data.py \
  --driver-set postgres_default \
  --driver-type postgres \
  --connection-string "postgresql+asyncpg://postgres:postgres@localhost:5432/fea_sample" \
  --database fea_sample \
  --customers 500 \
  --merchants 200 \
  --products 300 \
  --transactions 10000
```

### BigQuery

Generate data for BigQuery:

```bash
# First, authenticate with GCP
gcloud auth application-default login

# Then generate data using bigquery_default driver set
python scripts/generate_data.py \
  --driver-set bigquery_default \
  --driver-type bigquery \
  --database fea-bq \
  --customers 500 \
  --merchants 200 \
  --products 300 \
  --transactions 10000

# OR use service account JSON file
python scripts/generate_data.py \
  --driver-set bigquery_default \
  --driver-type bigquery \
  --connection-string "/path/to/service-account-key.json" \
  --database fea-bq \
  --customers 500 \
  --merchants 200 \
  --products 300 \
  --transactions 10000
```

**Note**: For BigQuery:
- `--connection-string` should be the path to a service account JSON file (or omit to use application default credentials)
- `--database` is the GCP Project ID (e.g., `fea-bq`)
- The script will use the driver set's `schema_name` field as the BigQuery dataset (stored in `fea_bq` database)
- Data is generated in-memory using SQLite, then inserted into BigQuery tables
- **API keys are NOT supported** - use `gcloud auth` or service account JSON

## Command-Line Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--driver-set` | string | `postgres_default` | Name of the driver set to create/use |
| `--driver-type` | choice | `postgres` | Driver type: `postgres` or `bigquery` |
| `--connection-string` | string | `postgresql+asyncpg://...` | Connection string (PostgreSQL) or service account JSON path (BigQuery) |
| `--database` | string | `fea_sample` | Database name (PostgreSQL) or Project ID (BigQuery) |
| `--customers` | int | 500 | Number of customers to generate |
| `--merchants` | int | 200 | Number of merchants to generate |
| `--products` | int | 300 | Number of products to generate |
| `--transactions` | int | 10000 | Number of transactions to generate |

## How It Works

### PostgreSQL Path
1. Creates/updates driver set in app database (`fea_bq`)
2. Connects to target PostgreSQL database
3. Creates tables using SQLAlchemy models
4. Generates and inserts synthetic data directly

### BigQuery Path
1. Creates/updates driver set in app database (`fea_bq`)
2. Creates BigQuery client with authentication
3. Creates dataset `{project_id}.{schema_name}` if needed (uses driver set's schema_name field)
4. Creates tables in BigQuery with appropriate schemas
5. Generates synthetic data in-memory using SQLite
6. Converts ORM objects to BigQuery-compatible dictionaries
7. Inserts data into BigQuery tables in batches

## Data Schema

The script generates data for 5 tables:

1. **markets** - Market/region data (US, MX, CA, UK)
2. **customers** - Customer information with demographics
3. **merchants** - Merchant/vendor data with categories
4. **products** - Product catalog with pricing
5. **transactions** - Transaction records with:
   - Amount, quantity, tax, discounts
   - Payment method, status
   - Fraud indicators and risk scores
   - Timestamps spanning last 365 days

## Examples

### Small test dataset (PostgreSQL)
```bash
python scripts/generate_data.py \
  --customers 10 \
  --merchants 5 \
  --products 20 \
  --transactions 50
```

### Large dataset for BigQuery
```bash
python scripts/generate_data.py \
  --driver-set bigquery_default \
  --driver-type bigquery \
  --database fea-bq-project \
  --customers 10000 \
  --merchants 2000 \
  --products 5000 \
  --transactions 100000
```

## Troubleshooting

### PostgreSQL connection errors
- Ensure PostgreSQL is running: `docker ps`
- Check database exists: `psql -U postgres -l`
- Verify connection string format

### BigQuery authentication errors
- Verify `GOOGLE_APPLICATION_CREDENTIALS` environment variable
- Check service account has BigQuery permissions
- Try `gcloud auth application-default login`

### Import errors
```bash
# For BigQuery support
pip install google-cloud-bigquery

# For SQLite in-memory support (should be included)
pip install aiosqlite
```

## Output

Successful run will show:
```
============================================================
Generating Synthetic Data for AI Feature Engineering
============================================================
Driver Set:   bigquery_default
Driver Type:  bigquery
Target:       fea-bq-project
============================================================

✓ Using existing driver set: bigquery_default (type: bigquery)
✓ Using existing BigQuery dataset: fea-bq-project.fea_sample
  ✓ Created BigQuery table: markets
  ✓ Created BigQuery table: customers
  ✓ Created BigQuery table: merchants
  ✓ Created BigQuery table: products
  ✓ Created BigQuery table: transactions

📝 Generating synthetic data in memory...
✓ Generated 4 markets
✓ Generated 500 customers
✓ Generated 200 merchants
✓ Generated 300 products
✓ Generated 10000 transactions

📤 Inserting data into BigQuery...
  ✓ Inserted 4 markets
  ✓ Inserted 500 customers
  ✓ Inserted 200 merchants
  ✓ Inserted 300 products
  ✓ Inserted 1000 transactions (1000/10000)
  ✓ Inserted 1000 transactions (2000/10000)
  ...
✓ BigQuery data insertion complete

============================================================
BigQuery Data Generation Complete!
============================================================
Driver Set:   bigquery_default
Project:      fea-bq-project
Dataset:      fea-bq-project.fea_sample
Markets:      4
Customers:    500
Merchants:    200
Products:     300
Transactions: 10000
============================================================
```
