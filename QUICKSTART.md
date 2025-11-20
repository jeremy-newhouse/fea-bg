# Quick Start Guide

Get the AI Feature Engineering up and running in 5 minutes!

## Prerequisites

- Python 3.12+
- Docker and Docker Compose
- OpenAI or Anthropic API key

## Setup Steps

### 1. Install Dependencies

```bash
# Option A: Using Poetry (recommended)
poetry install
poetry shell

# Option B: Using pip
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your API key
# Required: Set your OpenAI API key
OPENAI_API_KEY=sk-your-key-here

# Optional: Change LLM provider
# LLM_PROVIDER=anthropic
# ANTHROPIC_API_KEY=your-key-here
```

### 3. Start Database

```bash
# Start PostgreSQL in Docker
docker-compose up -d

# Verify it's running
docker-compose ps
```

### 4. Generate Sample Data

```bash
# This creates 10,000+ synthetic transactions
python scripts/generate_data.py
```

You should see output like:
```
============================================================
Generating Synthetic Data for AI Feature Engineering
============================================================

✓ Database tables created
✓ Generated 4 markets
✓ Generated 500 customers
✓ Generated 200 merchants
✓ Generated 300 products
✓ Generated 10000 transactions

============================================================
Data Generation Complete!
============================================================
```

### 5. Run the Application

```bash
# Start the FastAPI server
python app/main.py

# Or with uvicorn
uvicorn app.main:app --reload
```

Server starts at: http://localhost:8000

## Test the API

### Option 1: Interactive Docs

Open your browser to http://localhost:8000/docs

Click on "POST /api/v1/feature-engineering/" and try it out!

### Option 2: cURL

```bash
curl -X POST "http://localhost:8000/api/v1/feature-engineering/" \
  -H "Content-Type: application/json" \
  -d '{
    "market": "US",
    "start_date": "2024-01-01T00:00:00",
    "end_date": "2024-12-31T23:59:59",
    "max_features": 5
  }'
```

### Option 3: Python

```python
import httpx
import asyncio
from datetime import datetime

async def run_feature_engineering():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/api/v1/feature-engineering/",
            json={
                "market": "US",
                "start_date": "2024-01-01T00:00:00",
                "end_date": "2024-12-31T23:59:59",
                "max_features": 5
            }
        )
        return response.json()

result = asyncio.run(run_feature_engineering())
print(result)
```

## Understanding the Output

The API returns a complete feature engineering report:

```json
{
  "request": {...},           // Your input parameters
  "data_summary": {           // Transaction data statistics
    "total_transactions": 2543,
    "total_amount": "1254320.50",
    ...
  },
  "selected_features": [      // AI-selected features
    {
      "name": "transaction_amount_avg",
      "importance_score": 0.95,
      "selection_reason": "Strong indicator..."
    }
  ],
  "simulated_features": [     // Statistical distributions
    {
      "name": "transaction_amount_avg",
      "mean_value": 493.51,
      "std_dev": 125.43,
      "sample_values": [...]
    }
  ],
  "validation": {             // Quality checks
    "is_valid": true,
    "quality_score": 0.92,
    ...
  },
  "execution_time_seconds": 12.45
}
```

## Workflow Execution

When you call the API, this happens behind the scenes:

1. **Data Processor** fetches transactions for the specified market and date range
2. **Feature Selector** uses AI to select the most relevant features
3. **(Optional) Human Approval** - in POC mode, auto-approves
4. **Feature Simulator** generates statistical distributions
5. **Validator** performs quality checks
6. **Reporter** compiles the final results

All state is checkpointed in SQLite for fault tolerance!

## Troubleshooting

### Database connection error

Make sure PostgreSQL is running:
```bash
docker-compose ps
docker-compose logs postgres
```

### LLM API errors

Check your API key in `.env`:
```bash
cat .env | grep API_KEY
```

### Port already in use

Change the port in `.env`:
```bash
API_PORT=8001
```

## Next Steps

- Read the full [README.md](README.md) for detailed documentation
- Explore the API docs at http://localhost:8000/docs
- Check out the code structure in `app/`
- Try different markets: US, MX, CA, UK
- Experiment with date ranges and max_features

## Using Make Commands

If you have `make` installed:

```bash
make setup        # Complete setup
make run          # Run the server
make test         # Run tests
make format       # Format code
make lint         # Lint code
```

---

**Happy feature engineering! 🚀**
