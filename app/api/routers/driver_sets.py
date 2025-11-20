"""
Driver Sets API router.

Provides CRUD endpoints for managing driver set configurations.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.deps import get_db
from app.models import DriverSet
from app.schemas import (
    DriverSetCreate,
    DriverSetRead,
    DriverSetUpdate,
    DriverSetValidationResult,
)

router = APIRouter(prefix="/api/v1/driver-sets", tags=["driver-sets"])


@router.post("/", response_model=DriverSetRead, status_code=201)
async def create_driver_set(
    driver_set: DriverSetCreate,
    db: AsyncSession = Depends(get_db),
) -> DriverSetRead:
    """
    Create a new driver set.

    Args:
        driver_set: Driver set configuration
        db: Database session

    Returns:
        Created driver set

    Raises:
        HTTPException: If driver set name already exists
    """
    db_driver_set = DriverSet(**driver_set.model_dump())

    try:
        db.add(db_driver_set)
        await db.commit()
        await db.refresh(db_driver_set)
        return DriverSetRead.model_validate(db_driver_set)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail=f"Driver set with name '{driver_set.name}' already exists",
        )


@router.get("/", response_model=list[DriverSetRead])
async def list_driver_sets(
    active_only: bool = False,
    db: AsyncSession = Depends(get_db),
) -> list[DriverSetRead]:
    """
    List all driver sets.

    Args:
        active_only: Only return active driver sets
        db: Database session

    Returns:
        List of driver sets
    """
    query = select(DriverSet)
    if active_only:
        query = query.where(DriverSet.is_active == True)

    result = await db.execute(query.order_by(DriverSet.name))
    driver_sets = result.scalars().all()

    return [DriverSetRead.model_validate(ds) for ds in driver_sets]


@router.get("/{driver_set_id}", response_model=DriverSetRead)
async def get_driver_set(
    driver_set_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DriverSetRead:
    """
    Get a specific driver set by ID.

    Args:
        driver_set_id: Driver set UUID
        db: Database session

    Returns:
        Driver set details

    Raises:
        HTTPException: If driver set not found
    """
    result = await db.execute(select(DriverSet).where(DriverSet.id == driver_set_id))
    driver_set = result.scalar_one_or_none()

    if not driver_set:
        raise HTTPException(status_code=404, detail="Driver set not found")

    return DriverSetRead.model_validate(driver_set)


@router.get("/by-name/{driver_set_name}", response_model=DriverSetRead)
async def get_driver_set_by_name(
    driver_set_name: str,
    db: AsyncSession = Depends(get_db),
) -> DriverSetRead:
    """
    Get a specific driver set by name.

    Args:
        driver_set_name: Driver set name
        db: Database session

    Returns:
        Driver set details

    Raises:
        HTTPException: If driver set not found
    """
    result = await db.execute(
        select(DriverSet).where(DriverSet.name == driver_set_name)
    )
    driver_set = result.scalar_one_or_none()

    if not driver_set:
        raise HTTPException(
            status_code=404, detail=f"Driver set '{driver_set_name}' not found"
        )

    return DriverSetRead.model_validate(driver_set)


@router.put("/{driver_set_id}", response_model=DriverSetRead)
async def update_driver_set(
    driver_set_id: uuid.UUID,
    driver_set_update: DriverSetUpdate,
    db: AsyncSession = Depends(get_db),
) -> DriverSetRead:
    """
    Update an existing driver set.

    Args:
        driver_set_id: Driver set UUID
        driver_set_update: Fields to update
        db: Database session

    Returns:
        Updated driver set

    Raises:
        HTTPException: If driver set not found or update fails
    """
    result = await db.execute(select(DriverSet).where(DriverSet.id == driver_set_id))
    driver_set = result.scalar_one_or_none()

    if not driver_set:
        raise HTTPException(status_code=404, detail="Driver set not found")

    # Update only provided fields
    update_data = driver_set_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(driver_set, field, value)

    try:
        await db.commit()
        await db.refresh(driver_set)
        return DriverSetRead.model_validate(driver_set)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Update failed (possibly duplicate name)",
        )


@router.delete("/{driver_set_id}", status_code=204)
async def delete_driver_set(
    driver_set_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Delete a driver set.

    Args:
        driver_set_id: Driver set UUID
        db: Database session

    Raises:
        HTTPException: If driver set not found
    """
    result = await db.execute(select(DriverSet).where(DriverSet.id == driver_set_id))
    driver_set = result.scalar_one_or_none()

    if not driver_set:
        raise HTTPException(status_code=404, detail="Driver set not found")

    await db.delete(driver_set)
    await db.commit()


@router.post("/validate/{driver_set_name}", response_model=DriverSetValidationResult)
async def validate_driver_set(
    driver_set_name: str,
    db: AsyncSession = Depends(get_db),
) -> DriverSetValidationResult:
    """
    Validate a driver set by testing connection and checking tables.

    Args:
        driver_set_name: Driver set name to validate
        db: Database session

    Returns:
        Validation result with connection status and table availability

    Raises:
        HTTPException: If driver set not found
    """
    # Fetch driver set
    result = await db.execute(
        select(DriverSet).where(DriverSet.name == driver_set_name)
    )
    driver_set = result.scalar_one_or_none()

    if not driver_set:
        raise HTTPException(
            status_code=404, detail=f"Driver set '{driver_set_name}' not found"
        )

    # Test connection and check tables
    validation_result = DriverSetValidationResult(
        valid=False,
        message="",
        connection_successful=False,
        tables_found=[],
        missing_tables=[],
    )

    try:
        # Create temporary engine for validation
        engine = create_async_engine(driver_set.connection_string, echo=False)

        async with engine.begin() as conn:
            # Test connection
            validation_result.connection_successful = True

            # Query for tables in the schema
            query = f"""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = '{driver_set.schema_name}'
                AND table_type = 'BASE TABLE'
            """
            result = await conn.execute(query)
            existing_tables = [row[0] for row in result]

            validation_result.tables_found = existing_tables

            # Check which required tables are missing
            required_tables = set(driver_set.table_names)
            found_tables = set(existing_tables)
            missing_tables = required_tables - found_tables

            validation_result.missing_tables = list(missing_tables)

            if missing_tables:
                validation_result.valid = False
                validation_result.message = (
                    f"Connection successful but missing tables: {', '.join(missing_tables)}"
                )
            else:
                validation_result.valid = True
                validation_result.message = (
                    f"Valid: All {len(required_tables)} required tables found"
                )

        await engine.dispose()

    except Exception as e:
        validation_result.connection_successful = False
        validation_result.valid = False
        validation_result.message = f"Connection failed: {str(e)}"

    return validation_result


@router.get("/health/check", status_code=200)
async def health_check() -> dict[str, str]:
    """
    Health check endpoint.

    Returns:
        Health status
    """
    return {"status": "healthy", "service": "driver-sets"}
