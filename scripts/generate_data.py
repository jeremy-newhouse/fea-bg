"""
Synthetic data generator for the AI Feature Engineering.

Generates realistic transaction data for testing and demonstration.
Supports both PostgreSQL and BigQuery backends.
"""

from app.models.base import Base
from app.models import (
    Customer,
    DriverSet,
    Market,
    Merchant,
    PaymentMethod,
    Product,
    Transaction,
    TransactionStatus,
)
from app.core.database import AsyncSessionLocal
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select
from faker import Faker
import asyncio
import argparse
import random
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional

# Add project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))


# BigQuery imports (optional)
try:
    from google.cloud import bigquery
    from google.oauth2 import service_account
    BIGQUERY_AVAILABLE = True
except ImportError:
    BIGQUERY_AVAILABLE = False
    print("⚠ BigQuery client not installed. Install with: pip install google-cloud-bigquery")


fake = Faker()


async def get_or_create_driver_set(
    driver_set_name: str,
    connection_string: str,
    database_name: str,
    driver_type: str = "postgres"
) -> DriverSet:
    """
    Get or create a driver set in the app database.

    Args:
        driver_set_name: Name of the driver set
        connection_string: Connection string or API key
        database_name: Target database name
        driver_type: Type of driver (postgres or bigquery)

    Returns:
        DriverSet instance
    """
    async with AsyncSessionLocal() as db:
        # Check if driver set exists
        result = await db.execute(
            select(DriverSet).where(DriverSet.name == driver_set_name)
        )
        driver_set = result.scalar_one_or_none()

        if driver_set:
            print(
                f"✓ Using existing driver set: {driver_set_name} (type: {driver_set.type})")
            return driver_set

        # Create new driver set
        driver_set = DriverSet(
            name=driver_set_name,
            type=driver_type,
            connection_string=connection_string,
            database_name=database_name,
            schema_name="public",
            table_names=[
                "markets",
                "customers",
                "merchants",
                "products",
                "transactions",
            ],
            description=f"Default {driver_type} driver set for {database_name} sample data",
            is_active=True,
        )
        db.add(driver_set)
        await db.commit()
        await db.refresh(driver_set)

        print(
            f"✓ Created new driver set: {driver_set_name} (type: {driver_type})")
        return driver_set


async def create_tables(engine) -> None:
    """Create all database tables in the target PostgreSQL database."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    print("✓ PostgreSQL tables created in target database")


def create_bigquery_tables(client: 'bigquery.Client', dataset_id: str) -> None:
    """
    Create all BigQuery tables in the target dataset.

    Args:
        client: BigQuery client instance
        dataset_id: BigQuery dataset ID
    """
    if not BIGQUERY_AVAILABLE:
        raise ImportError("BigQuery client library not available")

    # Define BigQuery schemas for each table
    schemas = {
        "markets": [
            bigquery.SchemaField("id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("code", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("currency", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("timezone", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("is_active", "BOOLEAN", mode="REQUIRED"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
        ],
        "customers": [
            bigquery.SchemaField("id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("customer_code", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("email", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("first_name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("last_name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("date_of_birth", "DATE", mode="NULLABLE"),
            bigquery.SchemaField("country", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("is_active", "BOOLEAN", mode="REQUIRED"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
        ],
        "merchants": [
            bigquery.SchemaField("id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("merchant_code", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("category", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("description", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("country", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("is_active", "BOOLEAN", mode="REQUIRED"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
        ],
        "products": [
            bigquery.SchemaField("id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("sku", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("description", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("category", "STRING", mode="NULLABLE"),
            bigquery.SchemaField("price", "NUMERIC", mode="REQUIRED"),
            bigquery.SchemaField("is_active", "BOOLEAN", mode="REQUIRED"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
        ],
        "transactions": [
            bigquery.SchemaField("id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("transaction_code",
                                 "STRING", mode="REQUIRED"),
            bigquery.SchemaField("customer_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("merchant_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("product_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("market_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("transaction_date",
                                 "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("amount", "NUMERIC", mode="REQUIRED"),
            bigquery.SchemaField("quantity", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("unit_price", "NUMERIC", mode="REQUIRED"),
            bigquery.SchemaField("tax_amount", "NUMERIC", mode="NULLABLE"),
            bigquery.SchemaField(
                "discount_amount", "NUMERIC", mode="NULLABLE"),
            bigquery.SchemaField("status", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("payment_method", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("is_fraudulent", "BOOLEAN", mode="REQUIRED"),
            bigquery.SchemaField("risk_score", "NUMERIC", mode="NULLABLE"),
            bigquery.SchemaField("created_at", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("updated_at", "TIMESTAMP", mode="NULLABLE"),
        ],
    }

    # Create each table
    for table_name, schema in schemas.items():
        table_id = f"{dataset_id}.{table_name}"

        # Delete table if exists
        try:
            client.delete_table(table_id)
            print(f"  Deleted existing table: {table_name}")
        except Exception:
            pass  # Table doesn't exist

        # Create table
        table = bigquery.Table(table_id, schema=schema)
        table = client.create_table(table)
        print(f"  ✓ Created BigQuery table: {table_name}")

    print("✓ BigQuery tables created in target dataset")


async def generate_markets(db: AsyncSession, count: int = 4) -> list[Market]:
    """
    Generate market data.

    Args:
        db: Database session
        count: Number of markets to create

    Returns:
        List of created markets
    """
    markets_data = [
        {
            "code": "US",
            "name": "United States",
            "currency": "USD",
            "timezone": "America/New_York",
        },
        {
            "code": "MX",
            "name": "Mexico",
            "currency": "MXN",
            "timezone": "America/Mexico_City",
        },
        {
            "code": "CA",
            "name": "Canada",
            "currency": "CAD",
            "timezone": "America/Toronto",
        },
        {
            "code": "UK",
            "name": "United Kingdom",
            "currency": "GBP",
            "timezone": "Europe/London",
        },
    ]

    markets = []
    for data in markets_data[:count]:
        market = Market(**data, is_active=True)
        db.add(market)
        markets.append(market)

    await db.flush()
    print(f"✓ Generated {len(markets)} markets")
    return markets


async def generate_customers(db: AsyncSession, count: int = 500) -> list[Customer]:
    """
    Generate customer data.

    Args:
        db: Database session
        count: Number of customers to create

    Returns:
        List of created customers
    """
    customers = []
    countries = ["United States", "Mexico", "Canada", "United Kingdom"]

    for i in range(count):
        customer = Customer(
            customer_code=f"CUST{i+1:06d}",
            email=fake.unique.email(),
            first_name=fake.first_name(),
            last_name=fake.last_name(),
            date_of_birth=fake.date_of_birth(minimum_age=18, maximum_age=80),
            country=random.choice(countries),
            is_active=random.random() > 0.05,  # 95% active
        )
        db.add(customer)
        customers.append(customer)

    await db.flush()
    print(f"✓ Generated {len(customers)} customers")
    return customers


async def generate_merchants(db: AsyncSession, count: int = 200) -> list[Merchant]:
    """
    Generate merchant data.

    Args:
        db: Database session
        count: Number of merchants to create

    Returns:
        List of created merchants
    """
    merchants = []
    categories = [
        "Electronics",
        "Clothing",
        "Food & Beverage",
        "Home & Garden",
        "Health & Beauty",
        "Sports & Outdoors",
        "Books & Media",
        "Toys & Games",
        "Automotive",
        "Services",
    ]
    countries = ["United States", "Mexico", "Canada", "United Kingdom"]

    for i in range(count):
        merchant = Merchant(
            merchant_code=f"MERCH{i+1:06d}",
            name=fake.company(),
            category=random.choice(categories),
            description=fake.text(
                max_nb_chars=200) if random.random() > 0.3 else None,
            country=random.choice(countries),
            is_active=random.random() > 0.1,  # 90% active
        )
        db.add(merchant)
        merchants.append(merchant)

    await db.flush()
    print(f"✓ Generated {len(merchants)} merchants")
    return merchants


async def generate_products(db: AsyncSession, count: int = 300) -> list[Product]:
    """
    Generate product data.

    Args:
        db: Database session
        count: Number of products to create

    Returns:
        List of created products
    """
    products = []
    categories = [
        "Electronics",
        "Clothing",
        "Food & Beverage",
        "Home & Garden",
        "Health & Beauty",
        "Sports & Outdoors",
        "Books & Media",
        "Toys & Games",
        "Automotive",
        "Digital Products",
    ]

    for i in range(count):
        product = Product(
            sku=f"SKU{i+1:08d}",
            name=fake.bs().title(),
            description=fake.text(
                max_nb_chars=300) if random.random() > 0.2 else None,
            category=random.choice(categories),
            price=Decimal(str(round(random.uniform(5.0, 1000.0), 2))),
            is_active=random.random() > 0.05,  # 95% active
        )
        db.add(product)
        products.append(product)

    await db.flush()
    print(f"✓ Generated {len(products)} products")
    return products


async def generate_transactions(
    db: AsyncSession,
    customers: list[Customer],
    merchants: list[Merchant],
    products: list[Product],
    markets: list[Market],
    count: int = 10000,
) -> list[Transaction]:
    """
    Generate transaction data.

    Args:
        db: Database session
        customers: List of customers
        merchants: List of merchants
        products: List of products
        markets: List of markets
        count: Number of transactions to create

    Returns:
        List of created transactions
    """
    transactions = []
    payment_methods = [method.value for method in PaymentMethod]
    statuses = [status.value for status in TransactionStatus]

    # Generate transactions over last 365 days
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365)

    for i in range(count):
        # Random transaction date
        days_ago = random.randint(0, 365)
        transaction_date = end_date - timedelta(days=days_ago)

        # Select random entities
        product = random.choice(products)
        quantity = random.randint(1, 5)
        unit_price = product.price * Decimal(
            str(random.uniform(0.9, 1.1))
        )  # Price variance
        amount = unit_price * quantity

        # Calculate tax and discount
        tax_rate = Decimal(str(random.choice([0.0, 0.05, 0.08, 0.10, 0.13])))
        discount_rate = Decimal(
            str(random.choice([0.0, 0.05, 0.10, 0.15, 0.20])))

        tax_amount = amount * tax_rate
        discount_amount = amount * discount_rate
        final_amount = amount + tax_amount - discount_amount

        # Determine status (90% completed)
        if random.random() < 0.90:
            status = TransactionStatus.COMPLETED.value
        elif random.random() < 0.05:
            status = TransactionStatus.REFUNDED.value
        else:
            status = random.choice(
                [TransactionStatus.PENDING.value, TransactionStatus.FAILED.value]
            )

        # Risk score (higher for fraud)
        is_fraudulent = random.random() < 0.02  # 2% fraud rate
        if is_fraudulent:
            risk_score = Decimal(str(random.uniform(70.0, 99.0)))
        else:
            risk_score = Decimal(str(random.uniform(0.0, 40.0)))

        transaction = Transaction(
            transaction_code=f"TXN{i+1:010d}",
            customer_id=random.choice(customers).id,
            merchant_id=random.choice(merchants).id,
            product_id=product.id,
            market_id=random.choice(markets).id,
            transaction_date=transaction_date,
            amount=final_amount,
            quantity=quantity,
            unit_price=unit_price,
            tax_amount=tax_amount,
            discount_amount=discount_amount,
            status=status,
            payment_method=random.choice(payment_methods),
            is_fraudulent=is_fraudulent,
            risk_score=risk_score,
        )
        db.add(transaction)
        transactions.append(transaction)

        # Commit in batches to avoid memory issues
        if (i + 1) % 1000 == 0:
            await db.flush()
            print(f"  Generated {i + 1}/{count} transactions...")

    await db.flush()
    print(f"✓ Generated {len(transactions)} transactions")
    return transactions


def insert_bigquery_data(
    client: 'bigquery.Client',
    dataset_id: str,
    markets: list,
    customers: list,
    merchants: list,
    products: list,
    transactions: list
) -> None:
    """
    Insert generated data into BigQuery tables.

    Args:
        client: BigQuery client instance
        dataset_id: BigQuery dataset ID
        markets: List of market objects
        customers: List of customer objects
        merchants: List of merchant objects
        products: List of product objects
        transactions: List of transaction objects
    """
    if not BIGQUERY_AVAILABLE:
        raise ImportError("BigQuery client library not available")

    # Helper to convert ORM objects to dict
    def to_dict(obj, exclude_fields=None):
        from datetime import date

        exclude_fields = exclude_fields or []
        data = {}
        for col in obj.__table__.columns:
            if col.name in exclude_fields:
                continue
            val = getattr(obj, col.name)
            # Convert Decimal to float, rounded to 2 decimal places for currency
            if isinstance(val, Decimal):
                val = round(float(val), 2)
            # Convert float to rounded value (BigQuery NUMERIC supports max 9 decimal places)
            elif isinstance(val, float):
                val = round(val, 2)
            # Convert datetime to ISO string
            elif isinstance(val, datetime):
                val = val.isoformat()
            # Convert date to ISO string (YYYY-MM-DD)
            elif isinstance(val, date):
                val = val.isoformat()
            data[col.name] = val
        return data

    # Helper function to load data using load job (free tier compatible)
    def load_table(table_name, rows_data):
        if not rows_data:
            return

        table_id = f"{dataset_id}.{table_name}"

        # Use load_table_from_json for free tier compatibility
        job_config = bigquery.LoadJobConfig(
            write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        )

        load_job = client.load_table_from_json(
            rows_data,
            table_id,
            job_config=job_config,
        )

        # Wait for job to complete
        load_job.result()
        print(f"  ✓ Loaded {len(rows_data)} rows into {table_name}")

    # Insert markets
    if markets:
        rows = [to_dict(m) for m in markets]
        load_table("markets", rows)

    # Insert customers
    if customers:
        rows = [to_dict(c) for c in customers]
        load_table("customers", rows)

    # Insert merchants
    if merchants:
        rows = [to_dict(m) for m in merchants]
        load_table("merchants", rows)

    # Insert products
    if products:
        rows = [to_dict(p) for p in products]
        load_table("products", rows)

    # Insert transactions
    if transactions:
        rows = [to_dict(t) for t in transactions]
        load_table("transactions", rows)

    print("✓ BigQuery data insertion complete")


async def generate_all_data(
    driver_set_name: str = "postgres_default",
    connection_string: Optional[str] = None,
    database_name: Optional[str] = None,
    driver_type: Optional[str] = None,
    num_customers: int = 500,
    num_merchants: int = 200,
    num_products: int = 300,
    num_transactions: int = 10000,
) -> None:
    """
    Generate all synthetic data for PostgreSQL or BigQuery.

    Args:
        driver_set_name: Name of the driver set to use
        connection_string: Optional override for connection string
        database_name: Optional override for database/project name
        driver_type: Optional override for driver type
        num_customers: Number of customers to create
        num_merchants: Number of merchants to create
        num_products: Number of products to create
        num_transactions: Number of transactions to create
    """
    # First, try to fetch existing driver set to get its properties
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(DriverSet).where(DriverSet.name == driver_set_name)
        )
        existing_driver_set = result.scalar_one_or_none()

    if existing_driver_set:
        # Use driver set properties, allow command-line overrides
        final_driver_type = driver_type or existing_driver_set.type
        final_database_name = database_name or existing_driver_set.database_name
        final_connection_string = connection_string or existing_driver_set.connection_string
        print(f"✓ Found driver set: {driver_set_name}")
    else:
        # No existing driver set, use provided values or defaults
        final_driver_type = driver_type or "postgres"
        final_database_name = database_name or "fea_sample"
        final_connection_string = connection_string or "postgresql+asyncpg://postgres:postgres@localhost:5432/fea_sample"
        print(
            f"⚠ Driver set '{driver_set_name}' not found, will create new one")

    print("\n" + "=" * 60)
    print("Generating Synthetic Data for AI Feature Engineering")
    print("=" * 60)
    print(f"Driver Set:   {driver_set_name}")
    print(f"Driver Type:  {final_driver_type}")
    print(f"Target:       {final_database_name}")
    print("=" * 60 + "\n")

    # Get or create driver set in app database
    driver_set = await get_or_create_driver_set(
        driver_set_name, final_connection_string, final_database_name, final_driver_type
    )

    # Use final values for the rest of the function
    driver_type = final_driver_type
    database_name = final_database_name
    connection_string = final_connection_string

    if driver_type == "bigquery":
        # ========== BigQuery Path ==========
        if not BIGQUERY_AVAILABLE:
            raise ImportError(
                "BigQuery support requires google-cloud-bigquery. "
                "Install with: pip install google-cloud-bigquery"
            )

        # Create BigQuery client
        # connection_string can be:
        # 1. Path to service account JSON file
        # 2. Empty/None to use application default credentials
        # 3. API key (not directly supported by client library, will use default credentials)

        credentials = None
        if connection_string and connection_string.endswith('.json'):
            # Use service account credentials from JSON file
            from google.oauth2 import service_account
            credentials = service_account.Credentials.from_service_account_file(
                connection_string,
                scopes=["https://www.googleapis.com/auth/bigquery"],
            )
            print(
                f"✓ Using service account credentials from: {connection_string}")
            client = bigquery.Client(
                project=database_name, credentials=credentials)
        else:
            # Use application default credentials
            # User should run: gcloud auth application-default login
            print(f"⚠ Using application default credentials (run 'gcloud auth application-default login' if needed)")
            client = bigquery.Client(project=database_name)

        # Create tables in BigQuery
        # Use driver set's schema_name (which maps to dataset for BigQuery)
        dataset_name = driver_set.schema_name
        dataset_id = f"{database_name}.{dataset_name}"
        try:
            dataset = client.get_dataset(dataset_id)
            print(f"✓ Using existing BigQuery dataset: {dataset_id}")
        except Exception:
            # Create dataset if it doesn't exist
            dataset = bigquery.Dataset(dataset_id)
            dataset.location = "US"
            dataset = client.create_dataset(dataset, exists_ok=True)
            print(f"✓ Created BigQuery dataset: {dataset_id}")

        create_bigquery_tables(client, dataset_id)

        # Generate data in memory using SQLite
        print("\n📝 Generating synthetic data in memory...")
        memory_engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            echo=False,
        )

        # Only create tables needed for data generation (not feature store tables)
        # Feature store tables use JSONB which SQLite doesn't support
        async with memory_engine.begin() as conn:
            def create_only_data_tables(connection):
                # Only create tables we need for data generation
                tables_to_create = ['markets', 'customers',
                                    'merchants', 'products', 'transactions']
                for table in Base.metadata.sorted_tables:
                    if table.name in tables_to_create:
                        table.create(connection, checkfirst=True)

            await conn.run_sync(create_only_data_tables)

        memory_session_maker = async_sessionmaker(
            memory_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

        async with memory_session_maker() as db:
            try:
                markets = await generate_markets(db)
                customers = await generate_customers(db, num_customers)
                merchants = await generate_merchants(db, num_merchants)
                products = await generate_products(db, num_products)
                transactions = await generate_transactions(
                    db, customers, merchants, products, markets, num_transactions
                )
                await db.commit()

                # Insert data into BigQuery
                print("\n📤 Inserting data into BigQuery...")
                insert_bigquery_data(
                    client, dataset_id, markets, customers, merchants, products, transactions
                )

                print("\n" + "=" * 60)
                print("BigQuery Data Generation Complete!")
                print("=" * 60)
                print(f"Driver Set:   {driver_set_name}")
                print(f"Project:      {database_name}")
                print(f"Dataset:      {dataset_id}")
                print(f"Markets:      {len(markets)}")
                print(f"Customers:    {len(customers)}")
                print(f"Merchants:    {len(merchants)}")
                print(f"Products:     {len(products)}")
                print(f"Transactions: {len(transactions)}")
                print("=" * 60 + "\n")

            except Exception as e:
                print(f"\n❌ Error generating BigQuery data: {e}")
                raise
            finally:
                await memory_engine.dispose()

    else:
        # ========== PostgreSQL Path ==========
        target_engine = create_async_engine(
            connection_string,
            echo=False,
            pool_pre_ping=True,
        )

        target_session_maker = async_sessionmaker(
            target_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

        # Create tables in target database
        await create_tables(target_engine)

        # Generate data in target database
        async with target_session_maker() as db:
            try:
                markets = await generate_markets(db)
                customers = await generate_customers(db, num_customers)
                merchants = await generate_merchants(db, num_merchants)
                products = await generate_products(db, num_products)
                transactions = await generate_transactions(
                    db, customers, merchants, products, markets, num_transactions
                )

                await db.commit()

                print("\n" + "=" * 60)
                print("PostgreSQL Data Generation Complete!")
                print("=" * 60)
                print(f"Driver Set:   {driver_set_name}")
                print(f"Database:     {database_name}")
                print(f"Markets:      {len(markets)}")
                print(f"Customers:    {len(customers)}")
                print(f"Merchants:    {len(merchants)}")
                print(f"Products:     {len(products)}")
                print(f"Transactions: {len(transactions)}")
                print("=" * 60 + "\n")

            except Exception as e:
                await db.rollback()
                print(f"\n❌ Error generating PostgreSQL data: {e}")
                raise
            finally:
                await target_engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate synthetic data for AI Feature Engineering"
    )
    parser.add_argument(
        "--driver-set",
        default="postgres_default",
        help="Name of the driver set to use (default: postgres_default)",
    )
    parser.add_argument(
        "--driver-type",
        default=None,
        choices=["postgres", "bigquery"],
        help="Override driver type (default: use driver set's type)",
    )
    parser.add_argument(
        "--connection-string",
        default=None,
        help="Override connection string (default: use driver set's connection_string)",
    )
    parser.add_argument(
        "--database",
        default=None,
        help="Override target database/project (default: use driver set's database_name)",
    )
    parser.add_argument(
        "--customers",
        type=int,
        default=500,
        help="Number of customers to generate (default: 500)",
    )
    parser.add_argument(
        "--merchants",
        type=int,
        default=200,
        help="Number of merchants to generate (default: 200)",
    )
    parser.add_argument(
        "--products",
        type=int,
        default=300,
        help="Number of products to generate (default: 300)",
    )
    parser.add_argument(
        "--transactions",
        type=int,
        default=10000,
        help="Number of transactions to generate (default: 10000)",
    )

    args = parser.parse_args()

    asyncio.run(
        generate_all_data(
            driver_set_name=args.driver_set,
            connection_string=args.connection_string,
            database_name=args.database,
            driver_type=args.driver_type,
            num_customers=args.customers,
            num_merchants=args.merchants,
            num_products=args.products,
            num_transactions=args.transactions,
        )
    )
