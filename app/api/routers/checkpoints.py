"""
Checkpoint Management API router.

Provides endpoints for monitoring and managing LangGraph workflow checkpoints.
"""

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.graph.workflow import FeatureEngineeringWorkflow


router = APIRouter(prefix="/api/v1/checkpoints", tags=["checkpoints"])


class CheckpointInfo(BaseModel):
    """Information about a checkpoint."""

    thread_id: str
    checkpoint_ns: str
    checkpoint_id: str
    parent_checkpoint_id: str | None
    metadata: dict[str, Any]


class CheckpointListResponse(BaseModel):
    """Response for listing checkpoints."""

    total: int
    checkpoints: list[CheckpointInfo]


@router.get("/", response_model=CheckpointListResponse)
async def list_checkpoints() -> CheckpointListResponse:
    """
    List all workflow checkpoints.

    Returns a list of all checkpoint threads with their latest checkpoint state.

    Returns:
        List of checkpoint information

    Raises:
        HTTPException: If checkpoint pool is not initialized
    """
    try:
        if FeatureEngineeringWorkflow._checkpoint_pool is None:
            raise HTTPException(
                status_code=503,
                detail="Checkpoint pool not initialized",
            )

        # Query all checkpoints from the database
        async with FeatureEngineeringWorkflow._checkpoint_pool.connection() as conn:
            async with conn.cursor() as cur:
                # Get all distinct thread_ids and their latest checkpoint
                await cur.execute("""
                    SELECT DISTINCT ON (thread_id)
                        thread_id,
                        checkpoint_ns,
                        checkpoint_id,
                        parent_checkpoint_id,
                        metadata
                    FROM checkpoints
                    ORDER BY thread_id, checkpoint_id DESC
                """)

                checkpoints = []
                async for row in cur:
                    thread_id, checkpoint_ns, checkpoint_id, parent_id, metadata = row
                    checkpoints.append(
                        CheckpointInfo(
                            thread_id=thread_id,
                            checkpoint_ns=checkpoint_ns,
                            checkpoint_id=checkpoint_id,
                            parent_checkpoint_id=parent_id,
                            metadata=metadata or {},
                        )
                    )

                return CheckpointListResponse(
                    total=len(checkpoints),
                    checkpoints=checkpoints,
                )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error listing checkpoints: {str(e)}",
        )


@router.get("/{thread_id}", response_model=dict[str, Any])
async def get_checkpoint_status(thread_id: str) -> dict[str, Any]:
    """
    Get the current status and details of a specific workflow checkpoint.

    Args:
        thread_id: The workflow thread ID to query

    Returns:
        Checkpoint status including current step and state

    Raises:
        HTTPException: If checkpoint not found or pool not initialized
    """
    try:
        if FeatureEngineeringWorkflow._checkpoint_pool is None:
            raise HTTPException(
                status_code=503,
                detail="Checkpoint pool not initialized",
            )

        # Query the latest checkpoint for this thread
        async with FeatureEngineeringWorkflow._checkpoint_pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """
                    SELECT
                        checkpoint_id,
                        checkpoint_ns,
                        parent_checkpoint_id,
                        checkpoint,
                        metadata
                    FROM checkpoints
                    WHERE thread_id = %s
                    ORDER BY checkpoint_id DESC
                    LIMIT 1
                    """,
                    (thread_id,),
                )

                row = await cur.fetchone()
                if not row:
                    raise HTTPException(
                        status_code=404,
                        detail=f"No checkpoint found for thread_id: {thread_id}",
                    )

                checkpoint_id, checkpoint_ns, parent_id, checkpoint_data, metadata = (
                    row
                )

                # Parse the checkpoint data to get current state
                # The checkpoint includes the full state as serialized data
                return {
                    "thread_id": thread_id,
                    "checkpoint_id": checkpoint_id,
                    "checkpoint_ns": checkpoint_ns,
                    "parent_checkpoint_id": parent_id,
                    "metadata": metadata or {},
                    "checkpoint_exists": True,
                }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving checkpoint: {str(e)}",
        )


@router.delete("/{thread_id}", response_model=dict[str, str])
async def delete_checkpoint(thread_id: str) -> dict[str, str]:
    """
    Delete all checkpoints for a specific workflow thread.

    This removes all checkpoint history for the given thread_id from the database.

    Args:
        thread_id: The workflow thread ID to delete

    Returns:
        Success message

    Raises:
        HTTPException: If checkpoint pool not initialized or deletion fails
    """
    try:
        if FeatureEngineeringWorkflow._checkpoint_pool is None:
            raise HTTPException(
                status_code=503,
                detail="Checkpoint pool not initialized",
            )

        # Delete all checkpoints for this thread
        async with FeatureEngineeringWorkflow._checkpoint_pool.connection() as conn:
            async with conn.cursor() as cur:
                # First check if the thread exists
                await cur.execute(
                    "SELECT COUNT(*) FROM checkpoints WHERE thread_id = %s",
                    (thread_id,),
                )
                result = await cur.fetchone()
                count = result[0] if result else 0

                if count == 0:
                    raise HTTPException(
                        status_code=404,
                        detail=f"No checkpoints found for thread_id: {thread_id}",
                    )

                # Delete the checkpoints
                await cur.execute(
                    "DELETE FROM checkpoints WHERE thread_id = %s",
                    (thread_id,),
                )

                return {
                    "status": "success",
                    "message": f"Deleted {count} checkpoint(s) for thread_id: {thread_id}",
                }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error deleting checkpoint: {str(e)}",
        )


@router.get("/stats/summary", response_model=dict[str, Any])
async def get_checkpoint_stats() -> dict[str, Any]:
    """
    Get summary statistics about checkpoints.

    Returns aggregate statistics about checkpoint storage and usage.

    Returns:
        Statistics dictionary

    Raises:
        HTTPException: If checkpoint pool not initialized
    """
    try:
        if FeatureEngineeringWorkflow._checkpoint_pool is None:
            raise HTTPException(
                status_code=503,
                detail="Checkpoint pool not initialized",
            )

        async with FeatureEngineeringWorkflow._checkpoint_pool.connection() as conn:
            async with conn.cursor() as cur:
                # Get total checkpoints
                await cur.execute("SELECT COUNT(*) FROM checkpoints")
                result = await cur.fetchone()
                total_checkpoints = result[0] if result else 0

                # Get unique threads
                await cur.execute("SELECT COUNT(DISTINCT thread_id) FROM checkpoints")
                result = await cur.fetchone()
                unique_threads = result[0] if result else 0

                # Get table size (PostgreSQL specific)
                await cur.execute(
                    """
                    SELECT pg_size_pretty(pg_total_relation_size('checkpoints'))
                    """
                )
                result = await cur.fetchone()
                table_size = result[0] if result else "0 bytes"

                return {
                    "total_checkpoints": total_checkpoints,
                    "unique_threads": unique_threads,
                    "table_size": table_size,
                    "pool_status": {
                        "min_size": FeatureEngineeringWorkflow._checkpoint_pool.min_size,
                        "max_size": FeatureEngineeringWorkflow._checkpoint_pool.max_size,
                    },
                }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error retrieving checkpoint stats: {str(e)}",
        )
