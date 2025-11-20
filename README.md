# AI Feature Engineering

A multi-agent AI system for feature engineering using LangGraph and PostgreSQL. This POC demonstrates automated feature selection and simulation for transaction data analysis.

## Overview

This project implements a scalable multi-agent architecture for feature engineering:

- **6 Specialized Agents**: Orchestrator, Data Processor, Feature Selector, Simulator, Validator, Reporter
- **LangGraph Workflow**: State management with checkpointing and error recovery
- **PostgreSQL Database**: Synthetic transaction data for demo purposes
- **FastAPI Backend**: RESTful API for workflow execution
- **Full Pipeline**: From data ingestion to validated feature output

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                  FastAPI Application                    │
│                                                          │
│  POST /api/v1/feature-engineering                       │
│  {market: "US", start_date: "...", end_date: "..."}     │
└──────────────────┬──────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────┐
│              LangGraph Workflow                         │
│                                                          │
│  ┌──────────────┐    ┌──────────────┐                   │
│  │ Data         │───▶│ Feature      │                   │
│  │ Processor    │    │ Selector     │                   │
│  └──────────────┘    └──────┬───────┘                   │
│                             │                            │
│                             ▼                            │
│                      ┌──────────────┐                    │
│                      │ Human        │ (Optional)         │
│                      │ Approval     │                    │
│                      └──────┬───────┘                    │
│                             │                            │
│                             ▼                            │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────┐  │
│  │ Reporter     │◀───│ Validator    │◀───│ Feature  │  │
│  │              │    │              │    │Simulator │  │
│  └──────────────┘    └──────────────┘    └──────────┘  │
└─────────────────────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────┐
│         PostgreSQL Database                             │
│                                                          │
│  • Markets (US, Mexico, Canada, UK)                     │
│  • Customers (500+)                                      │
│  • Merchants (200+)                                      │
│  • Products (300+)                                       │
│  • Transactions (10,000+)                                │
└─────────────────────────────────────────────────────────┘
```

## Architecture Documentation

📚 **Comprehensive architecture documentation is available in the [`architecture/`](./architecture/) directory.**

This follows our organization's [Architecture Definition Standard](https://github.com/your-org/standards/blob/main/meta/architecture-definition.md) and includes:

- **[Overview](./architecture/overview.md)** - Project goals, stakeholders, timeline
- **[System Architecture](./architecture/system-architecture.md)** - High-level design with diagrams
- **[Multi-Agent Architecture](./architecture/agents.md)** - Agent workflow and responsibilities
- **[Technology Stack](./architecture/technology-stack.md)** - Technology choices and rationale
- **[Database](./architecture/database.md)** - Schema, ERD, design decisions
- **[API](./architecture/api.md)** - REST API endpoints and patterns
- **[Data Flow](./architecture/data-flow.md)** - Data flow through the pipeline
- **[Deployment](./architecture/deployment.md)** - Deployment and environments

**Quick Links:**
- 🎯 New to the project? Start with [architecture/overview.md](./architecture/overview.md)
- 🏗️ Understanding the design? See [architecture/system-architecture.md](./architecture/system-architecture.md)
- 🤖 Learning about agents? Read [architecture/agents.md](./architecture/agents.md)
- 🚀 Setting up deployment? Check [architecture/deployment.md](./architecture/deployment.md)

## Features

### Multi-Agent System
- **Data Processor**: Fetches and preprocesses transaction data
- **Feature Selector**: Uses LLM to select relevant features
- **Feature Simulator**: Generates statistical distributions
- **Validator**: Quality checks and validation
- **Reporter**: Comprehensive result compilation
- **Orchestrator**: Workflow coordination

### LangGraph Capabilities
- ✅ State management with Pydantic schemas
- ✅ SQLite-based checkpointing for fault tolerance
- ✅ Human-in-the-loop approval workflow
- ✅ Conditional routing and error handling
- ✅ Streaming execution with observability

### Production-Ready Features
- ✅ **Comprehensive Logging**: Timestamped logs with consistent formatting across all agents
- ✅ **Configurable Verbosity**: WARNING (production), INFO (development), DEBUG (troubleshooting)
- ✅ **Progress Tracking**: Real-time chunk execution and batch insert progress
- ✅ **Performance Monitoring**: Execution summaries with metrics and timing

### Data & Analytics
- Synthetic transaction data (10k+ records)
- Multi-market support (US, Mexico, Canada, UK)
- Fraud detection indicators
- Risk scoring
- Customer behavior patterns

## Tech Stack

- **Python 3.12+**
- **FastAPI** - Modern async web framework
- **LangGraph** - Agent orchestration
- **LangChain** - LLM integration
- **PostgreSQL 16** - Database
- **SQLAlchemy 2.0** - Async ORM
- **Pydantic v2** - Data validation
- **Poetry** - Dependency management

## Quick Start

### Prerequisites

- Python 3.12+
- PostgreSQL 16+ (or use Docker Compose)
- OpenAI or Anthropic API key

### 1. Clone and Setup

```bash
# Navigate to project directory
cd /Volumes/repos/fea-poc

# Option A: Install with Poetry (recommended)
poetry install
poetry shell

# Option B: Install with pip
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt

# Copy environment file
cp .env.example .env

# Edit .env and add your API key
# OPENAI_API_KEY=your-key-here
```

### 2. Start Database

```bash
# Using Docker Compose (recommended)
docker-compose up -d

# Wait for database to be ready
docker-compose logs -f postgres
```

### 3. Generate Synthetic Data

```bash
# Generate 10,000+ transaction records
python scripts/generate_data.py
```

Output:
```
============================================================
Generating Synthetic Data for AI Feature Engineering
============================================================

✓ Database tables created
✓ Generated 4 markets
✓ Generated 500 customers
✓ Generated 200 merchants
✓ Generated 300 products
  Generated 1000/10000 transactions...
  Generated 2000/10000 transactions...
  ...
✓ Generated 10000 transactions

============================================================
Data Generation Complete!
============================================================
Markets:      4
Customers:    500
Merchants:    200
Products:     300
Transactions: 10000
============================================================
```

### 4. Run the Application

```bash
# Start FastAPI server
python app/main.py

# Or using uvicorn directly
uvicorn app.main:app --reload
```

The API will be available at:
- **API**: http://localhost:8000
- **Docs**: http://localhost:8000/docs
- **Health**: http://localhost:8000/health

## Usage

### API Endpoints

#### 1. Run Feature Engineering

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

Response:
```json
{
  "request": {
    "market": "US",
    "start_date": "2024-01-01T00:00:00",
    "end_date": "2024-12-31T23:59:59",
    "max_features": 5
  },
  "data_summary": {
    "total_transactions": 2543,
    "total_amount": "1254320.50",
    "unique_customers": 387,
    "unique_merchants": 156,
    "unique_products": 245,
    "date_range": ["2024-01-01T00:00:00", "2024-12-31T23:59:59"]
  },
  "selected_features": [
    {
      "name": "transaction_amount_avg",
      "feature_type": "numerical",
      "description": "Average transaction amount",
      "importance_score": 0.95,
      "selection_reason": "Strong indicator of customer spending patterns"
    },
    ...
  ],
  "simulated_features": [
    {
      "name": "transaction_amount_avg",
      "mean_value": 493.51,
      "std_dev": 125.43,
      "min_value": 5.00,
      "max_value": 5000.00,
      "sample_values": [512.34, 478.90, ...]
    },
    ...
  ],
  "validation": {
    "is_valid": true,
    "quality_score": 0.92,
    "issues": [],
    "warnings": []
  },
  "execution_time_seconds": 12.45,
  "metadata": {
    "workflow_version": "1.0.0",
    "agents_executed": ["DataProcessor", "FeatureSelector", ...]
  }
}
```

#### 2. Get Database Stats

```bash
curl "http://localhost:8000/api/v1/database/stats"
```

#### 3. Get Available Markets

```bash
curl "http://localhost:8000/api/v1/database/markets"
```

### Interactive API Documentation

Visit http://localhost:8000/docs for interactive Swagger UI documentation.

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_api.py -v
```

## Development

### Code Quality

```bash
# Format code
black app/ tests/

# Lint code
ruff app/ tests/

# Type checking
mypy app/
```

### Database Migrations

```bash
# Create new migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Project Structure

```
fea-poc/
├── app/
│   ├── agents/              # LangGraph agent implementations
│   │   ├── base.py
│   │   ├── data_processor.py
│   │   ├── feature_selector.py
│   │   ├── feature_simulator.py
│   │   ├── validator.py
│   │   └── reporter.py
│   ├── api/                 # FastAPI routers
│   │   └── routers/
│   │       ├── feature_engineering.py
│   │       └── database.py
│   ├── core/                # Configuration
│   │   ├── config.py
│   │   ├── database.py
│   │   └── deps.py
│   ├── graph/               # LangGraph workflows
│   │   └── workflow.py
│   ├── models/              # SQLAlchemy models
│   │   ├── customer.py
│   │   ├── market.py
│   │   ├── merchant.py
│   │   ├── product.py
│   │   └── transaction.py
│   ├── schemas/             # Pydantic schemas
│   │   └── feature_engineering.py
│   └── main.py              # FastAPI app
├── architecture/            # 📚 Architecture documentation
│   ├── README.md
│   ├── overview.md
│   ├── system-architecture.md
│   ├── agents.md
│   ├── technology-stack.md
│   ├── database.md
│   ├── api.md
│   ├── data-flow.md
│   ├── deployment.md
│   └── diagrams/
│       ├── system-context.mmd
│       ├── agent-workflow.mmd
│       └── database-er.mmd
├── scripts/
│   └── generate_data.py     # Synthetic data generator
├── tests/                   # Test suite
├── alembic/                 # Database migrations
├── feature_packs/           # Generated feature pack markdown files
├── pyproject.toml          # Dependencies
├── docker-compose.yml      # PostgreSQL setup
├── ARCHITECTURE_CHANGELOG.md
├── FEATURE_PACK.md
└── README.md
```

## Configuration

Environment variables (`.env`):

```bash
# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/fea_poc

# API
API_HOST=0.0.0.0
API_PORT=8000
API_RELOAD=true

# LLM (choose one)
OPENAI_API_KEY=your-key-here
# ANTHROPIC_API_KEY=your-key-here
# LLM_PROVIDER=openai  # or 'anthropic'
# LLM_MODEL=gpt-4o-mini  # or 'claude-3-5-sonnet-20241022'

# LangGraph
LANGGRAPH_CHECKPOINT_PATH=./checkpoints

# Application
ENVIRONMENT=development

# Logging - Controls output verbosity and SQLAlchemy query logging
# WARNING (default): Production-ready, minimal output, SQL logging disabled
# INFO: Development mode with progress indicators, SQL logging disabled
# DEBUG: Full verbosity with SQLAlchemy query logging enabled
LOG_LEVEL=WARNING
```

## Limitations (POC Scope)

This is a proof-of-concept with intentional limitations:

- ❌ No authentication/authorization
- ❌ No distributed execution
- ❌ Simplified error handling
- ❌ Mock human approval (auto-approves)
- ❌ Limited to PostgreSQL (not BigQuery)
- ❌ Basic feature types only
- ❌ Single LLM provider at a time

## Future Enhancements

For a production system, consider:

- [ ] BigQuery integration for large-scale data
- [ ] Authentication and RBAC
- [ ] Real human-in-the-loop UI
- [ ] Advanced feature types (time-series, graph)
- [ ] Model training integration
- [ ] Distributed agent execution
- [ ] Advanced error recovery
- [ ] Monitoring and observability
- [ ] CI/CD pipeline

## License

MIT License - See LICENSE file for details

## Support

For issues or questions, please create an issue in the repository.

---

**Built with ❤️ using LangGraph, FastAPI, and PostgreSQL**
