# Database Setup Guide

There are two ways to set up the database for this POC:

## Option 1: Quick Setup (Recommended for POC)

The `generate_data.py` script automatically creates all tables:

```bash
# Start the database
docker-compose up -d

# Run the data generator (creates tables + data)
python scripts/generate_data.py
```

This approach:
- ✅ Drops and recreates tables (fresh start every time)
- ✅ Populates with synthetic data
- ✅ Perfect for POC/demo purposes
- ⚠️ Not suitable for production (data loss on re-run)

## Option 2: Using Alembic Migrations (Production-style)

For a more production-like setup with proper migrations:

### 1. Start the database
```bash
docker-compose up -d
```

### 2. Create initial migration
```bash
# Generate migration from models
alembic revision --autogenerate -m "initial_schema"
```

### 3. Apply migration
```bash
# Run the migration
alembic upgrade head
```

### 4. Generate data without creating tables

You'll need to modify `scripts/generate_data.py` to skip table creation:

```python
# Comment out this line in generate_all_data():
# await create_tables()
```

Then run:
```bash
python scripts/generate_data.py
```

### Useful Alembic Commands

```bash
# Check current migration status
alembic current

# View migration history
alembic history

# Upgrade to latest
alembic upgrade head

# Downgrade one version
alembic downgrade -1

# Create new migration
alembic revision --autogenerate -m "description"

# Generate SQL without applying
alembic upgrade head --sql
```

## Current Setup

For this POC, **Option 1 is already configured** and ready to use. Simply run:

```bash
python scripts/generate_data.py
```

The script will handle everything automatically!

## Troubleshooting

### Database connection error
```bash
# Check if PostgreSQL is running
docker-compose ps

# View logs
docker-compose logs postgres

# Restart database
docker-compose restart
```

### Tables already exist
The script drops and recreates tables automatically, so this shouldn't be an issue.

### Module import errors
Make sure you're running from the project root:
```bash
cd /Volumes/repos/fea-poc
python scripts/generate_data.py
```
