# API Architecture

**Version**: 1.0.0
**Last Updated**: 2025-11-18
**Status**: Active
**Related Standards**: [API Design](https://github.com/your-org/standards/blob/main/backend/api-design.md)

## Purpose

This document describes the REST API architecture, endpoints, request/response formats, and API design decisions.

## API Overview

- **Framework**: FastAPI 0.115+
- **Protocol**: HTTP/REST
- **Format**: JSON
- **Documentation**: Auto-generated OpenAPI (Swagger/ReDoc)
- **Base URL**: `http://localhost:8000` (development)
- **API Version**: v1 (implicit, no `/v1` prefix in POC)

## API Endpoints

### Feature Engineering

#### POST /feature-engineering

**Purpose**: Execute the complete feature engineering workflow

**Request**:
```json
{
  "market": "US",
  "start_date": "2024-01-01T00:00:00",
  "end_date": "2024-12-31T23:59:59",
  "max_features": 5
}
```

**Response** (200 OK):
```json
{
  "thread_id": "US_20251118_191509_bbf1b116",
  "request": {
    "market": "US",
    "start_date": "2024-01-01T00:00:00",
    "end_date": "2024-12-31T23:59:59",
    "max_features": 5
  },
  "data_summary": {
    "total_transactions": 10000,
    "total_amount": 5000000.00,
    "unique_customers": 2000,
    "unique_merchants": 500,
    "unique_products": 100,
    "date_range": ["2024-01-01T00:00:00", "2024-12-31T23:59:59"],
    "avg_transaction_amount": 500.00,
    "market": "US"
  },
  "selected_features": [
    {
      "name": "transaction_amount_avg",
      "feature_type": "numerical",
      "description": "Average transaction amount per customer",
      "importance_score": 0.95,
      "selection_reason": "Strong predictor of customer value and spending patterns"
    }
  ],
  "simulated_features": [
    {
      "name": "transaction_amount_avg",
      "mean_value": 493.51,
      "std_dev": 125.43,
      "min_value": 5.00,
      "max_value": 5000.00,
      "sample_values": [450.23, 512.67, 389.12, ...]
    }
  ],
  "validation": {
    "is_valid": true,
    "quality_score": 0.92,
    "issues": [],
    "warnings": []
  },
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
    "human_approval_required": true,
    "human_approved": true,
    "errors_encountered": 0
  }
}
```

**Error Response** (400 Bad Request):
```json
{
  "detail": {
    "message": "Validation error",
    "errors": [
      {
        "field": "max_features",
        "message": "Must be between 1 and 20"
      }
    ]
  }
}
```

**Error Response** (500 Internal Server Error):
```json
{
  "detail": {
    "message": "Workflow encountered errors",
    "errors": [
      "Data Processor error: No transactions found for market US"
    ]
  }
}
```

**cURL Example**:
```bash
curl -X POST "http://localhost:8000/feature-engineering" \
  -H "Content-Type: application/json" \
  -d '{
    "market": "US",
    "start_date": "2024-01-01T00:00:00",
    "end_date": "2024-12-31T23:59:59",
    "max_features": 5
  }'
```

**Python Example**:
```python
import requests

response = requests.post(
    "http://localhost:8000/feature-engineering",
    json={
        "market": "US",
        "start_date": "2024-01-01T00:00:00",
        "end_date": "2024-12-31T23:59:59",
        "max_features": 5
    }
)

report = response.json()
print(f"Quality Score: {report['validation']['quality_score']}")
```

---

### Database Information

#### GET /database/stats

**Purpose**: Get database statistics

**Response** (200 OK):
```json
{
  "total_transactions": 10000,
  "total_customers": 2000,
  "total_merchants": 500,
  "total_products": 100,
  "markets": 3
}
```

**cURL Example**:
```bash
curl "http://localhost:8000/database/stats"
```

#### GET /database/markets

**Purpose**: List available markets

**Response** (200 OK):
```json
{
  "markets": [
    {
      "code": "US",
      "name": "United States"
    },
    {
      "code": "MX",
      "name": "Mexico"
    },
    {
      "code": "CA",
      "name": "Canada"
    }
  ]
}
```

**cURL Example**:
```bash
curl "http://localhost:8000/database/markets"
```

---

### Checkpoint Management

#### GET /api/v1/checkpoints/

**Purpose**: List all workflow execution checkpoints

**Response** (200 OK):
```json
{
  "total": 4,
  "checkpoints": [
    {
      "thread_id": "US_20251118_191509_bbf1b116",
      "checkpoint_ns": "",
      "checkpoint_id": "1f0c4b2e-db18-677e-8005-3e266b3761cc",
      "parent_checkpoint_id": "1f0c4b2e-db12-604a-8004-97aeffb436f0",
      "metadata": {
        "step": 5,
        "source": "loop",
        "parents": {}
      }
    }
  ]
}
```

**cURL Example**:
```bash
curl "http://localhost:8000/api/v1/checkpoints/"
```

---

#### GET /api/v1/checkpoints/{thread_id}

**Purpose**: Get checkpoint details for a specific workflow execution

**Parameters**:
- `thread_id` (path): Workflow thread ID (e.g., `US_20251118_191509_bbf1b116`)

**Response** (200 OK):
```json
{
  "thread_id": "US_20251118_191509_bbf1b116",
  "checkpoint_id": "1f0c4b2e-db18-677e-8005-3e266b3761cc",
  "checkpoint_ns": "",
  "parent_checkpoint_id": "1f0c4b2e-db12-604a-8004-97aeffb436f0",
  "metadata": {
    "step": 5,
    "source": "loop",
    "parents": {}
  },
  "checkpoint_exists": true
}
```

**Error Response** (404 Not Found):
```json
{
  "detail": "No checkpoint found for thread_id: US_20251118_invalid"
}
```

**cURL Example**:
```bash
curl "http://localhost:8000/api/v1/checkpoints/US_20251118_191509_bbf1b116"
```

---

#### DELETE /api/v1/checkpoints/{thread_id}

**Purpose**: Delete all checkpoints for a workflow thread

**Parameters**:
- `thread_id` (path): Workflow thread ID to delete

**Response** (200 OK):
```json
{
  "status": "success",
  "message": "Deleted 7 checkpoint(s) for thread_id: US_20251118_191509_bbf1b116"
}
```

**Error Response** (404 Not Found):
```json
{
  "detail": "No checkpoints found for thread_id: US_20251118_invalid"
}
```

**cURL Example**:
```bash
curl -X DELETE "http://localhost:8000/api/v1/checkpoints/US_20251118_191509_bbf1b116"
```

---

#### GET /api/v1/checkpoints/stats/summary

**Purpose**: Get checkpoint storage statistics

**Response** (200 OK):
```json
{
  "total_checkpoints": 28,
  "unique_threads": 4,
  "table_size": "104 kB",
  "pool_status": {
    "min_size": 1,
    "max_size": 10
  }
}
```

**cURL Example**:
```bash
curl "http://localhost:8000/api/v1/checkpoints/stats/summary"
```

---

### Health & Info

#### GET /

**Purpose**: Root endpoint with API information

**Response** (200 OK):
```json
{
  "message": "AI Feature Engineering API",
  "version": "0.1.0",
  "docs": "/docs"
}
```

#### GET /health

**Purpose**: Health check endpoint

**Response** (200 OK):
```json
{
  "status": "healthy"
}
```

---

## Request/Response Schemas

### FeatureEngineeringRequest

```python
class FeatureEngineeringRequest(BaseModel):
    market: str = Field(
        ...,
        description="Market code (e.g., US, MX, CA)",
        examples=["US"]
    )
    start_date: datetime = Field(
        ...,
        description="Start date for transaction data"
    )
    end_date: datetime = Field(
        ...,
        description="End date for transaction data"
    )
    max_features: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of features to select"
    )

    @field_validator('end_date')
    def validate_date_range(cls, v, info):
        if 'start_date' in info.data and v < info.data['start_date']:
            raise ValueError('end_date must be after start_date')
        return v
```

**Validation Rules**:
- `market`: Required, non-empty string
- `start_date`: Required, valid datetime
- `end_date`: Required, valid datetime, must be after `start_date`
- `max_features`: Optional (default 5), must be 1-20

---

### FeatureEngineeringReport

**Response model with complete workflow results**

```python
class FeatureEngineeringReport(BaseModel):
    request: FeatureEngineeringRequest
    data_summary: TransactionData
    selected_features: list[SelectedFeature]
    simulated_features: list[SimulatedFeature]
    validation: ValidationResult
    execution_time_seconds: float
    metadata: dict[str, Any]
```

---

## API Design Patterns

### Dependency Injection

**Database Session**:
```python
from app.core.database import get_db

@router.post("/")
async def endpoint(
    request: MyRequest,
    db: AsyncSession = Depends(get_db)
) -> MyResponse:
    # db session auto-managed (commit/rollback/close)
    ...
```

### Error Handling

**Global Exception Handler**:
```python
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": {
                "message": "Internal server error",
                "error": str(exc)
            }
        }
    )
```

**Workflow Errors**:
```python
if final_state.errors:
    raise HTTPException(
        status_code=500,
        detail={
            "message": "Workflow encountered errors",
            "errors": final_state.errors
        }
    )
```

### Validation

**Automatic via Pydantic**:
- Type validation (int, str, datetime)
- Range validation (ge, le for numbers)
- Custom validators (@field_validator)
- Response model validation

**Example Error**:
```json
{
  "detail": [
    {
      "type": "int_parsing",
      "loc": ["body", "max_features"],
      "msg": "Input should be a valid integer",
      "input": "abc"
    }
  ]
}
```

---

## CORS Configuration

**Current Setup** (POC):
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**Pilot Configuration**:
```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://app.example.com",
        "https://admin.example.com"
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
```

---

## Authentication & Authorization

### Current (POC)

❌ **Not Implemented**:
- No authentication required
- No authorization checks
- No API keys
- Public endpoints

### Pilot Requirements

**Authentication**:
```python
from fastapi.security import OAuth2PasswordBearer

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

@router.post("/feature-engineering")
async def endpoint(
    request: FeatureEngineeringRequest,
    token: str = Depends(oauth2_scheme)
):
    user = await verify_token(token)
    # ... rest of logic
```

**Authorization**:
- Role-based access control (RBAC)
- Market-level permissions
- Feature quota limits per user

---

## Rate Limiting

### Current (POC)

❌ **Not Implemented**

### Pilot Requirements

**Strategy**: Token bucket algorithm
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@router.post("/feature-engineering")
@limiter.limit("10/minute")
async def endpoint(request: Request, ...):
    ...
```

**Limits** (proposed):
- Global: 100 requests/minute
- Per user: 10 requests/minute
- Per endpoint: Custom limits

---

## API Documentation

### Auto-Generated Docs

**Swagger UI**: `http://localhost:8000/docs`
- Interactive API testing
- Try-it-out functionality
- Request/response examples

**ReDoc**: `http://localhost:8000/redoc`
- Clean, readable documentation
- Better for sharing with stakeholders

### OpenAPI Schema

**URL**: `http://localhost:8000/openapi.json`

**Example**:
```json
{
  "openapi": "3.1.0",
  "info": {
    "title": "AI Feature Engineering",
    "description": "Multi-agent AI system for feature engineering",
    "version": "0.1.0"
  },
  "paths": {
    "/feature-engineering": {
      "post": {
        "summary": "Run Feature Engineering",
        "operationId": "run_feature_engineering",
        "requestBody": {...},
        "responses": {...}
      }
    }
  }
}
```

---

## API Versioning

### Current (POC)

**No explicit versioning**: Single version implied

### Pilot Strategy

**URL-based versioning**:
```
/v1/feature-engineering
/v2/feature-engineering
```

**Header-based versioning** (alternative):
```
X-API-Version: 1.0
```

**Version Deprecation**:
- Support N and N-1 versions
- 6-month deprecation notice
- Clear migration guides

---

## Performance Considerations

### Response Times

| Endpoint | Target | Actual (POC) |
|----------|--------|--------------|
| POST /feature-engineering | < 30s | 15-25s |
| GET /database/stats | < 500ms | 100-300ms |
| GET /database/markets | < 100ms | 50-100ms |
| GET /health | < 50ms | 10-30ms |

### Optimization Strategies

**Caching** (future):
- Cache LLM responses (Redis)
- Cache database stats (5-minute TTL)
- CDN for static docs

**Async Processing** (future):
- Queue long-running requests (Celery)
- WebSocket for progress updates
- Background job status endpoint

**Connection Pooling**:
- Database connection pooling (configured)
- HTTP connection reuse

---

## Error Response Standards

### Standard Error Format

```json
{
  "detail": {
    "message": "Human-readable error message",
    "error_code": "SPECIFIC_ERROR_CODE",
    "errors": [
      "Detailed error 1",
      "Detailed error 2"
    ],
    "timestamp": "2024-11-18T10:30:00Z",
    "request_id": "uuid-here"
  }
}
```

### HTTP Status Codes

| Code | Usage | Example |
|------|-------|---------|
| 200 | Success | Feature engineering completed |
| 400 | Bad Request | Invalid request parameters |
| 401 | Unauthorized | Missing/invalid auth token (future) |
| 403 | Forbidden | Insufficient permissions (future) |
| 404 | Not Found | Market not found |
| 429 | Too Many Requests | Rate limit exceeded (future) |
| 500 | Internal Server Error | Workflow failure, LLM error |
| 503 | Service Unavailable | Database connection failed |

---

## Request/Response Examples

### Successful Request

**Request**:
```bash
POST /feature-engineering
Content-Type: application/json

{
  "market": "US",
  "start_date": "2024-01-01T00:00:00",
  "end_date": "2024-12-31T23:59:59",
  "max_features": 3
}
```

**Response**: 200 OK (see schema above)

### Validation Error

**Request**:
```json
{
  "market": "",
  "start_date": "2024-01-01T00:00:00",
  "end_date": "2023-12-31T23:59:59",
  "max_features": 100
}
```

**Response**: 400 Bad Request
```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "market"],
      "msg": "String should have at least 1 character"
    },
    {
      "type": "value_error",
      "loc": ["body", "end_date"],
      "msg": "end_date must be after start_date"
    },
    {
      "type": "less_than_equal",
      "loc": ["body", "max_features"],
      "msg": "Input should be less than or equal to 20"
    }
  ]
}
```

### Workflow Error

**Response**: 500 Internal Server Error
```json
{
  "detail": {
    "message": "Workflow encountered errors",
    "errors": [
      "Data Processor error: No transactions found for market UK",
      "Feature Selector error: LLM API rate limit exceeded"
    ]
  }
}
```

---

## API Testing

### Manual Testing

**Tools**:
- cURL (command line)
- Postman (GUI)
- Swagger UI (built-in)

**Example Postman Collection**:
```json
{
  "info": {
    "name": "AI Feature Engineering"
  },
  "item": [
    {
      "name": "Run Feature Engineering",
      "request": {
        "method": "POST",
        "url": "{{base_url}}/feature-engineering",
        "body": {...}
      }
    }
  ]
}
```

### Automated Testing

**Pytest + httpx**:
```python
from httpx import AsyncClient

@pytest.mark.asyncio
async def test_feature_engineering_endpoint():
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post(
            "/feature-engineering",
            json={
                "market": "US",
                "start_date": "2024-01-01T00:00:00",
                "end_date": "2024-12-31T23:59:59",
                "max_features": 5
            }
        )
    assert response.status_code == 200
    data = response.json()
    assert data["validation"]["is_valid"] is True
```

---

## Related Documentation

- [System Architecture](./system-architecture.md) - FastAPI integration
- [Technology Stack](./technology-stack.md) - FastAPI details
- [Agents](./agents.md) - Workflow execution

---

*Part of the AI Feature Engineering Architecture Documentation*
