# System Architecture

**Version**: 1.1.0
**Last Updated**: 2025-11-19
**Status**: Active
**Related Standards**: [Architecture Patterns](https://github.com/your-org/standards/blob/main/architecture/README.md)

## Purpose

This document describes the high-level system architecture of the AI Feature Engineering, including system components, interactions, and deployment architecture.

## System Overview

The AI Feature Engineering is a **multi-agent AI system** built on LangGraph that automates feature engineering workflows. It follows a **pipeline architecture** where data flows through specialized agents in a coordinated workflow.

### Architecture Style

- **Pattern**: Multi-Agent Pipeline Architecture
- **Orchestration**: LangGraph StateGraph with conditional routing
- **Communication**: Shared state dictionary passed between agents
- **Execution**: Asynchronous streaming execution model
- **State Management**: PostgreSQL checkpoint persistence enabled
- **Multi-Backend**: Conditional agent routing for PostgreSQL and BigQuery

## System Context Diagram

```mermaid
graph TB
    User[User/Developer]
    Admin[Administrator]
    System[AI Feature Engineering]
    LLM[LLM Provider<br/>Claude/GPT]
    DB[(PostgreSQL/BigQuery<br/>Database)]

    User -->|API Requests| System
    Admin -->|Manages| DB
    System -->|Queries| DB
    System -->|AI Requests| LLM
    System -->|Generates| FP[Feature Pack<br/>Markdown Files]

    style System fill:#4CAF50,stroke:#2E7D32,color:#fff
    style DB fill:#FF9800,stroke:#E65100,color:#fff
    style LLM fill:#9C27B0,stroke:#6A1B9A,color:#fff
```

### External Actors

| Actor | Role | Interaction |
|-------|------|-------------|
| **User/Developer** | Initiates feature engineering requests | POST /feature-engineering endpoint |
| **Administrator** | Manages database, infrastructure | Database setup, data generation |
| **LLM Provider** | Provides AI reasoning capabilities | Feature selection, analysis |
| **PostgreSQL/BigQuery** | Stores transaction data | Data queries, persistence |

## Container Diagram

```mermaid
graph TB
    subgraph "User Layer"
        Client[API Client<br/>cURL/Postman/Script]
    end

    subgraph "Application Layer"
        API[FastAPI Application<br/>Port 8000]
        WF[LangGraph Workflow<br/>State Management]
    end

    subgraph "Agent Layer"
        QO[Query Optimizer<br/>BigQuery Only]
        DP[Data Processor<br/>PostgreSQL/BigQuery Variants]
        FS[Feature Selector<br/>Agent]
        SIM[Feature Simulator<br/>Agent]
        VAL[Validator<br/>Agent]
        MAT[Feature Materializer<br/>PostgreSQL/BigQuery Variants]
        REP[Reporter<br/>PostgreSQL/BigQuery Variants]
    end

    subgraph "Data Layer"
        DB[(PostgreSQL/BigQuery<br/>Data Source)]
        FStore[(PostgreSQL/BigQuery<br/>Feature Store)]
    end

    subgraph "External Services"
        LLM[Anthropic/OpenAI<br/>LLM API]
    end

    Client -->|HTTPS| API
    API -->|Initializes| WF
    WF -->|Orchestrates| QO
    WF -->|Orchestrates| DP
    WF -->|Orchestrates| FS
    WF -->|Orchestrates| SIM
    WF -->|Orchestrates| VAL
    WF -->|Orchestrates| MAT
    WF -->|Orchestrates| REP

    QO -->|Sample & Estimate| DB
    DP -->|SQL Queries| DB
    FS -->|AI Calls| LLM
    MAT -->|Materializes| FStore
    REP -->|Publishes| FStore

    style API fill:#2196F3,stroke:#1565C0,color:#fff
    style WF fill:#4CAF50,stroke:#2E7D32,color:#fff
    style DB fill:#FF9800,stroke:#E65100,color:#fff
    style LLM fill:#9C27B0,stroke:#6A1B9A,color:#fff
```

### Container Descriptions

#### FastAPI Application
- **Technology**: FastAPI 0.115+
- **Responsibilities**:
  - REST API endpoint exposure
  - Request validation
  - Response formatting
  - Error handling
  - API documentation
- **Communication**: HTTP/HTTPS

#### LangGraph Workflow
- **Technology**: LangGraph 0.2+
- **Responsibilities**:
  - Agent orchestration
  - State management
  - Conditional routing
  - Execution streaming
  - Error recovery (future)
- **Communication**: In-process Python calls

#### Agent Layer
- **Technology**: Custom Python classes with LangChain integration
- **Responsibilities**: Specialized processing (see [agents.md](./agents.md))
- **Communication**: Shared state dictionary

#### Data Source (PostgreSQL/BigQuery)
- **Technology**: PostgreSQL 16+ or BigQuery
- **Responsibilities**:
  - Transaction data storage
  - Dimension tables (markets, customers, merchants, products)
  - Data persistence
- **Communication**:
  - PostgreSQL: asyncpg protocol
  - BigQuery: google-cloud-bigquery client

#### Feature Store (PostgreSQL/BigQuery)
- **Technology**: PostgreSQL or BigQuery
- **Responsibilities**:
  - Store feature pack metadata
  - Store materialized feature data
  - Store feature pack reports
  - Versioned feature documentation
- **Communication**:
  - PostgreSQL: asyncpg protocol
  - BigQuery: google-cloud-bigquery client

## Component Diagram

### API Application Components

```mermaid
graph LR
    subgraph "FastAPI Application"
        Main[main.py<br/>App Entry]
        FE[feature_engineering.py<br/>Router]
        DB_Router[database.py<br/>Router]
        Config[config.py<br/>Settings]
        Database[database.py<br/>Session Manager]
    end

    Main --> FE
    Main --> DB_Router
    Main --> Config
    FE --> Database
    DB_Router --> Database

    style Main fill:#64B5F6,color:#fff
    style FE fill:#64B5F6,color:#fff
```

### Agent Components

```mermaid
graph TB
    subgraph "Agent Layer"
        Base[BaseAgent<br/>Abstract Base]
        DP_PG[PostgresDataProcessorAgent]
        DP_BQ[BigQueryDataProcessorAgent]
        FS[FeatureSelectorAgent]
        SIM[FeatureSimulatorAgent]
        VAL[ValidatorAgent]
        MAT_PG[PostgresFeatureMaterializerAgent]
        MAT_BQ[BigQueryFeatureMaterializerAgent]
        REP_PG[PostgresReporterAgent]
        REP_BQ[BigQueryReporterAgent]
    end

    Base -.->|Inherits| DP_PG
    Base -.->|Inherits| DP_BQ
    Base -.->|Inherits| FS
    Base -.->|Inherits| SIM
    Base -.->|Inherits| VAL
    Base -.->|Inherits| MAT_PG
    Base -.->|Inherits| MAT_BQ
    Base -.->|Inherits| REP_PG
    Base -.->|Inherits| REP_BQ

    style Base fill:#81C784,color:#fff
    style DP fill:#64B5F6,color:#fff
    style FS fill:#64B5F6,color:#fff
    style SIM fill:#64B5F6,color:#fff
    style VAL fill:#64B5F6,color:#fff
    style REP fill:#64B5F6,color:#fff
```

### Data Model Components

```mermaid
graph LR
    subgraph "Database Models"
        Base[Base + TimestampMixin]
        Market[Market]
        Customer[Customer]
        Merchant[Merchant]
        Product[Product]
        Transaction[Transaction]
    end

    Base -.->|Inherits| Market
    Base -.->|Inherits| Customer
    Base -.->|Inherits| Merchant
    Base -.->|Inherits| Product
    Base -.->|Inherits| Transaction

    Transaction -->|FK| Market
    Transaction -->|FK| Customer
    Transaction -->|FK| Merchant
    Transaction -->|FK| Product

    style Base fill:#FFB74D,color:#fff
    style Transaction fill:#64B5F6,color:#fff
```

## Execution Flow

### Request Lifecycle

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI
    participant WF as LangGraph Workflow
    participant DB as PostgreSQL
    participant LLM as Claude/GPT
    participant FS as Filesystem

    Client->>API: POST /feature-engineering
    API->>API: Validate request
    API->>WF: Initialize workflow state
    WF->>WF: Execute agent pipeline

    WF->>DB: 1. Data Processor: Query transactions
    DB-->>WF: Transaction data

    WF->>LLM: 2. Feature Selector: Select features
    LLM-->>WF: Selected features list

    Note over WF: 3. Human approval check<br/>(auto-approved in POC)

    WF->>WF: 4. Feature Simulator: Generate stats

    WF->>WF: 5. Validator: Check quality

    WF->>FS: 6. Reporter: Save feature pack
    FS-->>WF: File path

    WF-->>API: Final state with report
    API-->>Client: FeatureEngineeringReport JSON
```

### State Transitions

```mermaid
stateDiagram-v2
    [*] --> DataProcessor: Initialize request
    DataProcessor --> FeatureSelector: Data loaded
    FeatureSelector --> HumanApproval: Features selected
    FeatureSelector --> FeatureSimulator: Auto-approve
    HumanApproval --> FeatureSimulator: Approved
    FeatureSimulator --> Validator: Features simulated
    Validator --> Reporter: Validation passed
    Reporter --> [*]: Report generated

    DataProcessor --> Error: DB Error
    FeatureSelector --> Error: LLM Error
    Validator --> Error: Quality Failed
    Error --> [*]: Return error
```

## Deployment Architecture

### Development Environment

```mermaid
graph TB
    subgraph "Developer Machine"
        subgraph "Docker"
            PG[(PostgreSQL<br/>Container)]
        end

        subgraph "Python Virtual Env"
            API[FastAPI<br/>localhost:8000]
            WF[LangGraph<br/>Workflow]
        end

        FS[(/feature_packs/)]
    end

    API --> WF
    WF --> PG
    API --> FS

    Internet[Internet] -->|API Calls| LLM[Anthropic/OpenAI<br/>Cloud API]
    WF -->|AI Requests| LLM

    style API fill:#2196F3,color:#fff
    style PG fill:#FF9800,color:#fff
```

### Future Production Architecture (Pilot)

```mermaid
graph TB
    subgraph "Cloud Environment"
        LB[Load Balancer]

        subgraph "Application Tier"
            API1[FastAPI Instance 1]
            API2[FastAPI Instance 2]
        end

        subgraph "Data Tier"
            BQ[(BigQuery<br/>Production Data)]
            PG[(PostgreSQL<br/>Metadata)]
            Redis[(Redis<br/>Cache)]
        end

        subgraph "Storage"
            S3[Cloud Storage<br/>Feature Packs]
        end
    end

    LB --> API1
    LB --> API2
    API1 --> BQ
    API2 --> BQ
    API1 --> PG
    API2 --> PG
    API1 --> Redis
    API2 --> Redis
    API1 --> S3
    API2 --> S3

    style LB fill:#4CAF50,color:#fff
    style BQ fill:#FF9800,color:#fff
```

## Scalability Considerations

### Current POC Limitations

| Aspect | POC Design | Limitation |
|--------|-----------|------------|
| **Concurrency** | Single request at a time | No request queuing |
| **State Management** | PostgreSQL checkpoints | No workflow resume from checkpoints |
| **Database** | PostgreSQL or BigQuery | No connection pooling optimization |
| **LLM Calls** | Sequential | No batching or caching |
| **Feature Storage** | PostgreSQL or BigQuery tables | No distributed caching |

### Pilot Enhancements

| Enhancement | Benefit | Priority |
|------------|---------|----------|
| **Request Queue** | Handle concurrent requests | High |
| **State Persistence** | Resume failed workflows | High |
| **Connection Pooling** | Better database performance | Medium |
| **LLM Caching** | Reduce API costs | High |
| **Cloud Storage** | Distributed feature packs | Medium |
| **Horizontal Scaling** | Handle increased load | Low |

## Security Architecture

### Current Security Measures

✅ **Implemented**
- Environment variable configuration (.env)
- API key protection (not in code)
- SQL injection protection (ORM parameterization)
- CORS configuration

❌ **Not Implemented (POC)**
- Authentication/Authorization
- Rate limiting
- Request encryption (HTTPS)
- API key rotation
- Audit logging
- Input sanitization beyond Pydantic

### Pilot Security Requirements

- [ ] OAuth2/JWT authentication
- [ ] Role-based access control (RBAC)
- [ ] HTTPS enforcement
- [ ] Rate limiting per user/tenant
- [ ] Comprehensive audit logging
- [ ] API key rotation policy
- [ ] Data encryption at rest
- [ ] Compliance validation (GDPR, etc.)

## Performance Characteristics

### POC Performance Targets

| Metric | Target | Actual |
|--------|--------|--------|
| **End-to-end latency** | < 30s | ~15-25s |
| **Database query time** | < 2s | ~1-3s |
| **LLM response time** | < 10s | ~5-15s (varies) |
| **Feature pack generation** | < 1s | ~0.5s |
| **Memory usage** | < 512MB | ~200-400MB |

### Performance Bottlenecks

1. **LLM API Calls**: Variable latency (5-15s)
2. **Sequential Execution**: No parallelization
3. **No Caching**: Repeated LLM calls for same inputs

## Monitoring and Observability

### Current Logging

- Console output with agent execution steps
- Error messages with stack traces
- Execution time tracking

### Pilot Requirements

- [ ] Structured logging (JSON)
- [ ] Application Performance Monitoring (APM)
- [ ] Distributed tracing
- [ ] Metrics dashboard (latency, throughput, errors)
- [ ] Alert configuration
- [ ] Log aggregation service

## Technology Constraints

### Language Runtime

- **Python 3.12+**: Required for modern type hints
- **Async/Await**: All I/O operations must be async

### Framework Constraints

- **LangGraph**: State must be Pydantic models
- **FastAPI**: Requires uvicorn for async support
- **SQLAlchemy 2.0**: Async engine required

### Resource Constraints

- **LLM API Limits**: Rate limits vary by provider
- **Database Connections**: Limited by PostgreSQL config
- **Memory**: Constrained by container/server

## Related Documentation

- [Multi-Agent Architecture](./agents.md) - Detailed agent descriptions
- [Data Flow](./data-flow.md) - Data flow through agents
- [Technology Stack](./technology-stack.md) - Technology choices
- [Database Architecture](./database.md) - Database schema
- [API Architecture](./api.md) - REST API design

---

*Part of the AI Feature Engineering Architecture Documentation*
