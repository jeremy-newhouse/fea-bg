# Deployment Architecture

**Version**: 1.0.0
**Last Updated**: 2025-11-18
**Status**: Active
**Related Standards**: [DevOps Standards](https://github.com/your-org/standards/blob/main/devops/README.md)

## Purpose

This document describes deployment environments, setup procedures, and infrastructure configuration for the AI Feature Engineering.

## Deployment Overview

### Current (POC)

- **Environment**: Local development
- **Platform**: macOS/Linux
- **Containerization**: Docker (PostgreSQL only)
- **Deployment Method**: Manual setup
- **Monitoring**: Console logging only

### Future (Pilot)

- **Environment**: Cloud (AWS/GCP/Azure)
- **Platform**: Kubernetes cluster
- **Containerization**: Full Docker deployment
- **Deployment Method**: CI/CD pipeline
- **Monitoring**: APM, metrics, logging service

---

## Development Environment

### Prerequisites

| Requirement | Version | Purpose |
|------------|---------|---------|
| **Python** | 3.12+ | Runtime |
| **pip** | Latest | Package manager |
| **Docker** | 20.10+ | PostgreSQL container |
| **Docker Compose** | 2.0+ | Container orchestration |
| **Git** | 2.30+ | Version control |

### Environment Setup

#### 1. Clone Repository

```bash
git clone https://github.com/your-org/fea-poc.git
cd fea-poc
```

#### 2. Create Virtual Environment

```bash
python -m venv env
source env/bin/activate  # macOS/Linux
env\Scripts\activate      # Windows
```

#### 3. Install Dependencies

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt  # Optional: dev tools
```

#### 4. Configure Environment

```bash
cp .env.example .env

# Edit .env with your values
vim .env
```

**Required Configuration**:
```bash
# Database
DATABASE_URL=postgresql+asyncpg://postgres:mysecretpassword@localhost:5432/fea_poc

# LLM Provider (choose one)
ANTHROPIC_API_KEY=sk-ant-api03-...
# OR
OPENAI_API_KEY=sk-...

# LLM Configuration
LLM_PROVIDER=anthropic  # or openai
LLM_MODEL=claude-sonnet-4-5  # or gpt-4o-mini

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
API_RELOAD=true

# Environment
ENVIRONMENT=development
LOG_LEVEL=INFO
```

#### 5. Start Database

```bash
docker-compose up -d postgres
```

**Verify**:
```bash
docker ps  # Should show postgres container running
docker logs fea-poc-postgres-1  # Check logs
```

#### 6. Generate Synthetic Data

```bash
python scripts/generate_data.py
```

**Expected Output**:
```
Creating database tables...
Generating markets...
Created 3 markets
Generating customers...
Created 2000 customers
Generating merchants...
Created 500 merchants
Generating products...
Created 100 products
Generating transactions...
Created 10000 transactions
Data generation complete!
```

#### 7. Start API Server

```bash
python run.py
```

**Expected Output**:
```
============================================================
AI Feature Engineering - Starting Up
============================================================
Environment: development
LLM Provider: anthropic
Database: postgresql+asyncpg://postgres:***@localhost:5432/fea_poc
============================================================

INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

#### 8. Verify API

**Browser**: http://localhost:8000/docs

**cURL**:
```bash
curl http://localhost:8000/health
# Expected: {"status":"healthy"}
```

---

## Docker Deployment (POC)

### Current Setup

**docker-compose.yml**:
```yaml
version: '3.8'

services:
  postgres:
    image: postgres:16
    container_name: fea-poc-postgres
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: mysecretpassword
      POSTGRES_DB: fea_poc
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
```

### Full Docker Deployment (Future)

**Dockerfile**:
```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Expose port
EXPOSE 8000

# Run application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**docker-compose.yml** (Full Stack):
```yaml
version: '3.8'

services:
  api:
    build: .
    container_name: fea-poc-api
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      postgres:
        condition: service_healthy
    volumes:
      - ./feature_packs:/app/feature_packs
    restart: unless-stopped

  postgres:
    image: postgres:16
    container_name: fea-poc-postgres
    environment:
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: mysecretpassword
      POSTGRES_DB: fea_poc
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U postgres"]
      interval: 10s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
```

**Commands**:
```bash
# Build and start
docker-compose up --build -d

# View logs
docker-compose logs -f api

# Stop
docker-compose down

# Full cleanup (including volumes)
docker-compose down -v
```

---

## Cloud Deployment (Pilot)

### Architecture

```mermaid
graph TB
    subgraph "Cloud Provider (AWS/GCP/Azure)"
        LB[Load Balancer]

        subgraph "Kubernetes Cluster"
            subgraph "Namespace: fea-poc"
                API1[API Pod 1]
                API2[API Pod 2]
                API3[API Pod 3]
            end

            subgraph "Data Services"
                CloudSQL[(Cloud SQL<br/>PostgreSQL)]
                Redis[(Redis<br/>Managed)]
            end

            subgraph "Storage"
                S3[Object Storage<br/>Feature Packs]
            end
        end

        subgraph "Monitoring"
            Prometheus[Prometheus]
            Grafana[Grafana]
            Logs[Log Aggregation]
        end
    end

    Internet[Internet] --> LB
    LB --> API1
    LB --> API2
    LB --> API3

    API1 --> CloudSQL
    API2 --> CloudSQL
    API3 --> CloudSQL

    API1 --> Redis
    API2 --> Redis
    API3 --> Redis

    API1 --> S3
    API2 --> S3
    API3 --> S3

    API1 -.->|Metrics| Prometheus
    API2 -.->|Metrics| Prometheus
    API3 -.->|Metrics| Prometheus

    Prometheus --> Grafana
    API1 -.->|Logs| Logs
    API2 -.->|Logs| Logs
    API3 -.->|Logs| Logs

    style LB fill:#4CAF50,color:#fff
    style CloudSQL fill:#FF9800,color:#fff
    style Redis fill:#F44336,color:#fff
```

### Kubernetes Deployment

**Deployment Manifest** (k8s/deployment.yaml):
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: fea-poc-api
  namespace: fea-poc
spec:
  replicas: 3
  selector:
    matchLabels:
      app: fea-poc-api
  template:
    metadata:
      labels:
        app: fea-poc-api
    spec:
      containers:
      - name: api
        image: gcr.io/your-project/fea-poc:latest
        ports:
        - containerPort: 8000
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: fea-poc-secrets
              key: database-url
        - name: ANTHROPIC_API_KEY
          valueFrom:
            secretKeyRef:
              name: fea-poc-secrets
              key: anthropic-api-key
        resources:
          requests:
            memory: "512Mi"
            cpu: "500m"
          limits:
            memory: "1Gi"
            cpu: "1000m"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 30
        readinessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 10
```

**Service Manifest** (k8s/service.yaml):
```yaml
apiVersion: v1
kind: Service
metadata:
  name: fea-poc-api-service
  namespace: fea-poc
spec:
  type: LoadBalancer
  selector:
    app: fea-poc-api
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
```

**ConfigMap** (k8s/configmap.yaml):
```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: fea-poc-config
  namespace: fea-poc
data:
  ENVIRONMENT: "production"
  LOG_LEVEL: "INFO"
  LLM_PROVIDER: "anthropic"
  LLM_MODEL: "claude-sonnet-4-5"
  API_HOST: "0.0.0.0"
  API_PORT: "8000"
```

**Secrets** (k8s/secrets.yaml):
```yaml
apiVersion: v1
kind: Secret
metadata:
  name: fea-poc-secrets
  namespace: fea-poc
type: Opaque
data:
  database-url: <base64-encoded-url>
  anthropic-api-key: <base64-encoded-key>
```

---

## CI/CD Pipeline

### GitHub Actions Workflow

**.github/workflows/deploy.yml**:
```yaml
name: Deploy to Production

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.12'

      - name: Install dependencies
        run: |
          pip install -r requirements.txt
          pip install -r requirements-dev.txt

      - name: Run tests
        run: |
          pytest tests/ -v --cov=app

      - name: Lint
        run: |
          black --check app/ tests/
          mypy app/

  build:
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v3

      - name: Build Docker image
        run: |
          docker build -t gcr.io/${{ secrets.GCP_PROJECT }}/fea-poc:${{ github.sha }} .

      - name: Push to GCR
        run: |
          echo ${{ secrets.GCP_SA_KEY }} | docker login -u _json_key --password-stdin gcr.io
          docker push gcr.io/${{ secrets.GCP_PROJECT }}/fea-poc:${{ github.sha }}

  deploy:
    needs: build
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - uses: actions/checkout@v3

      - name: Deploy to Kubernetes
        run: |
          kubectl set image deployment/fea-poc-api \
            api=gcr.io/${{ secrets.GCP_PROJECT }}/fea-poc:${{ github.sha }} \
            --namespace=fea-poc
```

---

## Environment Configuration

### Development

```bash
ENVIRONMENT=development
LOG_LEVEL=DEBUG
API_RELOAD=true
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/fea_poc
```

**Characteristics**:
- Auto-reload on code changes
- Verbose logging
- Local database
- No authentication
- CORS allow all

### Staging

```bash
ENVIRONMENT=staging
LOG_LEVEL=INFO
API_RELOAD=false
DATABASE_URL=postgresql+asyncpg://user:pass@staging-db:5432/fea_poc
```

**Characteristics**:
- Production-like environment
- Cloud database
- Authentication enabled
- Limited CORS
- Performance monitoring

### Production

```bash
ENVIRONMENT=production
LOG_LEVEL=WARNING
API_RELOAD=false
DATABASE_URL=postgresql+asyncpg://user:pass@prod-db:5432/fea_poc
```

**Characteristics**:
- High availability (3+ replicas)
- Managed database (Cloud SQL)
- Full authentication/authorization
- Strict CORS
- APM monitoring
- Automated backups

---

## Monitoring & Logging

### Health Checks

**Endpoint**: `GET /health`

**Kubernetes Probes**:
- **Liveness**: Checks if app is alive
- **Readiness**: Checks if app is ready for traffic

**Checks Performed**:
- API responding
- Database connectivity (future)
- LLM API accessibility (future)

### Metrics (Future)

**Prometheus Metrics**:
```python
from prometheus_client import Counter, Histogram

# Request metrics
request_count = Counter('requests_total', 'Total requests')
request_duration = Histogram('request_duration_seconds', 'Request duration')
llm_call_duration = Histogram('llm_call_duration_seconds', 'LLM call duration')
feature_pack_generated = Counter('feature_packs_generated_total', 'Feature packs generated')
```

**Grafana Dashboard**:
- Request rate
- Error rate
- Latency (p50, p95, p99)
- LLM API costs
- Database query performance

### Logging

**Current** (POC):
```python
print(f"[{agent_name}] Processing data...")
```

**Production**:
```python
import structlog

logger = structlog.get_logger()
logger.info("processing_data", agent=agent_name, market=market)
```

**Log Aggregation**: CloudWatch, Stackdriver, or ELK stack

---

## Scaling Strategy

### Horizontal Scaling

**Kubernetes HPA**:
```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: fea-poc-api-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: fea-poc-api
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

### Vertical Scaling

**Resource Requests** (Pilot):
- Small: 512MB RAM, 500m CPU (dev)
- Medium: 1GB RAM, 1000m CPU (staging)
- Large: 2GB RAM, 2000m CPU (production)

---

## Security

### Secrets Management

**Development**: `.env` file (gitignored)

**Production**:
- Kubernetes Secrets
- Cloud Secret Manager (AWS Secrets Manager, GCP Secret Manager)
- Vault (HashiCorp)

### Network Security

- Private database (no public IP)
- API Gateway with WAF
- TLS/SSL encryption (HTTPS only)
- Network policies (Kubernetes)
- VPC/Firewall rules

---

## Backup & Recovery

### Database Backups

**Automated Backups**:
- Daily full backups
- Point-in-time recovery (7-day retention)
- Cross-region replication

**Manual Backups**:
```bash
# PostgreSQL dump
pg_dump -h hostname -U username -d fea_poc > backup.sql

# Restore
psql -h hostname -U username -d fea_poc < backup.sql
```

### Feature Pack Backups

**Cloud Storage Versioning**:
- Enable versioning on S3/GCS bucket
- 90-day retention policy
- Lifecycle management for old versions

---

## Disaster Recovery

### Recovery Time Objective (RTO)

**Target**: < 1 hour

**Procedure**:
1. Detect outage (monitoring alerts)
2. Assess damage (logs, metrics)
3. Restore database from backup (15 min)
4. Redeploy application (10 min)
5. Verify functionality (10 min)
6. Resume traffic (5 min)

### Recovery Point Objective (RPO)

**Target**: < 5 minutes

**Strategy**: Continuous replication + automated backups

---

## Cost Optimization

### Resource Costs (Estimated Monthly - Pilot)

| Resource | Cost | Notes |
|----------|------|-------|
| Kubernetes Cluster | $200 | 3-node cluster |
| Cloud SQL (PostgreSQL) | $150 | db-n1-standard-2 |
| Cloud Storage | $10 | Feature packs |
| Load Balancer | $20 | Single LB |
| Monitoring | $50 | Prometheus + Grafana |
| **Total** | **$430/month** | Excluding LLM API costs |

### LLM API Costs

**Anthropic Claude** (variable):
- Input: $3 per 1M tokens
- Output: $15 per 1M tokens
- Estimated: $100-500/month (depends on usage)

**Optimization**:
- Cache responses (Redis) - Save 70-90%
- Batch requests - Save 20-30%
- Use cheaper models for simple tasks

---

## Related Documentation

- [System Architecture](./system-architecture.md) - Overall architecture
- [Technology Stack](./technology-stack.md) - Technology details

---

*Part of the AI Feature Engineering Architecture Documentation*
