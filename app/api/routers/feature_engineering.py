"""
Feature Engineering API router.

Provides endpoints for running the feature engineering workflow.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_db
from app.graph import create_workflow
from app.schemas import (
    FeatureEngineeringReport,
    FeatureEngineeringRequest,
    WorkflowState,
)

router = APIRouter(prefix="/api/v1/feature-engineering", tags=["feature-engineering"])


@router.post("/", response_model=FeatureEngineeringReport, status_code=200)
async def run_feature_engineering(
    request: FeatureEngineeringRequest,
    db: AsyncSession = Depends(get_db),
) -> FeatureEngineeringReport:
    """
    Run the feature engineering workflow.

    This endpoint triggers the multi-agent LangGraph workflow that:
    1. Fetches and processes transaction data
    2. Selects relevant features using AI
    3. Simulates feature distributions
    4. Validates the results
    5. Generates a comprehensive report

    Args:
        request: Feature engineering request parameters
        db: Database session

    Returns:
        Feature engineering report with all results

    Raises:
        HTTPException: If the workflow encounters errors
    """
    try:
        # Generate unique thread ID for this workflow execution
        thread_id = f"{request.market}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"

        # Create initial workflow state with thread ID
        initial_state = WorkflowState(request=request, thread_id=thread_id)

        # Create and execute the workflow
        workflow = await create_workflow(db)
        final_state = await workflow.execute(initial_state, thread_id=thread_id)

        # Check for errors
        if final_state.errors:
            raise HTTPException(
                status_code=500,
                detail={
                    "message": "Workflow encountered errors",
                    "errors": final_state.errors,
                },
            )

        # Check if report was generated
        if not final_state.report:
            raise HTTPException(
                status_code=500,
                detail="Workflow completed but no report was generated",
            )

        return final_state.report

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}",
        )


@router.get("/health", status_code=200)
async def health_check() -> dict[str, str]:
    """
    Health check endpoint.

    Returns:
        Health status
    """
    return {"status": "healthy", "service": "feature-engineering"}
