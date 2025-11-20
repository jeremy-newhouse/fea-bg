# Feature engineering request to Postgres driver set
curl -X POST "http://localhost:8000/api/v1/feature-engineering/" \
      -H "Content-Type: application/json" \
      -d '{
        "driver_set_name": "postgres_default",
        "market": "US",
        "start_date": "2024-01-01T00:00:00",
        "end_date": "2024-12-31T23:59:59",
        "max_features": 5
      }'

# Feature engineering request to BigQuery driver set (US market)
curl -X POST "http://localhost:8000/api/v1/feature-engineering/" \
      -H "Content-Type: application/json" \
      -d '{
        "driver_set_name": "bigquery_default",
        "market": "US",
        "start_date": "2020-01-01T00:00:00",
        "end_date": "2025-11-18T23:59:59",
        "max_features": 5
      }'

# Feature engineering request to BigQuery driver set (MX market)
curl -X POST "http://localhost:8000/api/v1/feature-engineering/" \
    -H "Content-Type: application/json" \
    -d '{
      "driver_set_name": "bigquery_default",
      "market": "MX",
      "start_date": "2020-01-01T00:00:00",
      "end_date": "2025-11-18T23:59:59",
      "max_features": 5
    }'

# Populate BigQuery with synthetic data
python scripts/generate_data.py \
  --driver-set bigquery_default \
  --customers 10000 \
  --merchants 500 \
  --products 1000 \
  --transactions 10000000

  # Populate Postgres with synthetic data
python scripts/generate_data.py \
  --driver-set postgres_default \
  --customers 1000 \
  --merchants 50 \
  --products 100 \
  --transactions 1000000

# Cleanup BigQuery feature store
curl -X DELETE "http://localhost:8000/api/v1/feature-store/bigquery/cleanup?confirm=true"
