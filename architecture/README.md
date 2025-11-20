# AI Feature Engineering Architecture

**Version**: 1.1.0
**Last Updated**: 2025-11-19
**Status**: Active
**Project**: Feature Engineering Multi-Agent System POC

## Overview

This directory contains comprehensive architecture documentation for the AI Feature Engineering, a LangGraph-based multi-agent AI system for automated feature engineering on transaction data.

## Documentation Structure

### Project Overview
- **[overview.md](./overview.md)** - Project summary, goals, and stakeholders

### System Architecture
- **[system-architecture.md](./system-architecture.md)** - High-level system architecture with diagrams
- **[agents.md](./agents.md)** - Multi-agent workflow and responsibilities
- **[data-flow.md](./data-flow.md)** - Data flow through the pipeline

### Technology
- **[technology-stack.md](./technology-stack.md)** - Technology choices and rationale
- **[database.md](./database.md)** - Database schema and design decisions
- **[api.md](./api.md)** - API architecture and endpoints
- **[feature-store.md](./feature-store.md)** - Feature store architecture and usage

### Infrastructure
- **[deployment.md](./deployment.md)** - Deployment architecture and environments

### Diagrams
- **[diagrams/](./diagrams/)** - Mermaid diagram source files

## Quick Navigation

### For Developers
- Start with [overview.md](./overview.md) to understand project goals
- Review [system-architecture.md](./system-architecture.md) for system design
- See [agents.md](./agents.md) for agent workflow details
- Check [technology-stack.md](./technology-stack.md) for tech stack

### For Data Scientists
- Review [agents.md](./agents.md) for feature engineering pipeline
- See [data-flow.md](./data-flow.md) for data processing flow
- Check [database.md](./database.md) for schema details
- Read [feature-store.md](./feature-store.md) for feature versioning and serving

### For DevOps
- See [deployment.md](./deployment.md) for deployment setup
- Review [technology-stack.md](./technology-stack.md) for infrastructure

## Key Architectural Decisions

| Decision | Rationale | Document |
|----------|-----------|----------|
| LangGraph for orchestration | Built-in state management, checkpointing, agent coordination | [system-architecture.md](./system-architecture.md) |
| Multi-agent architecture | Separation of concerns, modularity, scalability | [agents.md](./agents.md) |
| Multi-backend support (PostgreSQL + BigQuery) | Flexibility for both local dev and cloud production | [database.md](./database.md) |
| FastAPI for REST API | Async support, automatic docs, type safety | [api.md](./api.md) |
| Synthetic data generation | POC demo without real data dependencies | [database.md](./database.md) |
| PostgreSQL checkpoint persistence | Full workflow state tracking and recovery | [system-architecture.md](./system-architecture.md) |
| Custom feature store | Full control, follows industry patterns, auto-publishing | [feature-store.md](./feature-store.md) |

## Architecture Principles

1. **Modularity**: Each agent has a single, well-defined responsibility
2. **Scalability**: Design allows for easy addition of new agents
3. **State Management**: LangGraph provides centralized state tracking
4. **Type Safety**: Pydantic schemas ensure data validation
5. **Async-First**: All I/O operations are asynchronous
6. **Documentation-First**: Comprehensive docs auto-generated

## System Highlights

```mermaid
graph TB
    User[User/API] -->|POST /feature-engineering| API[FastAPI]
    API -->|Initialize| WF[LangGraph Workflow]

    WF -->|1| DP[Data Processor]
    WF -->|2| FS[Feature Selector]
    WF -->|3| SIM[Feature Simulator]
    WF -->|4| VAL[Validator]
    WF -->|5| REP[Reporter]

    DP -->|Query| DB[(PostgreSQL/BigQuery<br/>Data Source)]
    FS -->|AI Analysis| LLM[Claude/GPT]
    REP -->|Generate| FP[Feature Pack MD]
    REP -->|Auto-Publish| FStore[(Feature Store<br/>PostgreSQL/BigQuery)]

    style WF fill:#4CAF50,stroke:#2E7D32,color:#fff
    style API fill:#2196F3,stroke:#1565C0,color:#fff
    style DB fill:#FF9800,stroke:#E65100,color:#fff
    style FStore fill:#9C27B0,stroke:#6A1B9A,color:#fff
```

## Related Standards

This project follows standards from the organization's standards repository:

- [Backend Python Standards](https://github.com/your-org/standards/blob/main/backend/python.md)
- [FastAPI Standards](https://github.com/your-org/standards/blob/main/backend/tech-stack.md)
- [Database Naming Conventions](https://github.com/your-org/standards/blob/main/database/naming-conventions.md)
- [Architecture Patterns](https://github.com/your-org/standards/blob/main/architecture/README.md)

## Changelog

See [ARCHITECTURE_CHANGELOG.md](../ARCHITECTURE_CHANGELOG.md) for version history.

---

*Part of the AI Feature Engineering Documentation*
*Generated following [Architecture Definition Standard](https://github.com/your-org/standards/blob/main/meta/architecture-definition.md)*
