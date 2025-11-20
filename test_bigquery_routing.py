"""
Simple test script to verify BigQuery routing works.
Tests that the workflow routes to BigQuery agents when using bigquery_default driver set.
"""

import asyncio
from datetime import datetime

from app.graph.workflow import FeatureEngineeringWorkflow
from app.core.database import get_db
from app.schemas.feature_engineering import (
    WorkflowState,
    FeatureEngineeringRequest,
)


async def test_bigquery_routing():
    """Test that workflow routes to BigQuery agents."""
    print("\n" + "=" * 60)
    print("Testing BigQuery Workflow Routing")
    print("=" * 60)

    async for db in get_db():
        try:
            # Create workflow
            workflow = FeatureEngineeringWorkflow(db)

            # Create request with bigquery_default driver set
            request = FeatureEngineeringRequest(
                market="US",
                start_date=datetime(2024, 1, 1),
                end_date=datetime(2024, 12, 31),
                driver_set_name="bigquery_default",  # This should route to BigQuery agents
                max_features=3,
            )

            # Create initial state
            state = WorkflowState(
                request=request,
                start_time=datetime.now(),
                thread_id="test_bigquery_routing",
            )

            # Test routing functions
            print("\nTesting routing functions:")
            print("-" * 60)

            data_processor_node = workflow._route_to_data_processor(state)
            print(f"✓ Data Processor routes to: {data_processor_node}")
            assert data_processor_node == "bigquery_data_processor", (
                f"Expected bigquery_data_processor, got {data_processor_node}"
            )

            materializer_node = workflow._route_to_materializer(state)
            print(f"✓ Materializer routes to: {materializer_node}")
            assert materializer_node == "bigquery_feature_materializer", (
                f"Expected bigquery_feature_materializer, got {materializer_node}"
            )

            reporter_node = workflow._route_to_reporter(state)
            print(f"✓ Reporter routes to: {reporter_node}")
            assert reporter_node == "bigquery_reporter", (
                f"Expected bigquery_reporter, got {reporter_node}"
            )

            print("\n" + "=" * 60)
            print("✅ All routing tests passed!")
            print("=" * 60)

            # Also test PostgreSQL routing for comparison
            print("\nTesting PostgreSQL routing (for comparison):")
            print("-" * 60)

            postgres_request = FeatureEngineeringRequest(
                market="US",
                start_date=datetime(2024, 1, 1),
                end_date=datetime(2024, 12, 31),
                driver_set_name="postgres_default",  # This should route to PostgreSQL agents
                max_features=3,
            )

            postgres_state = WorkflowState(
                request=postgres_request,
                start_time=datetime.now(),
                thread_id="test_postgres_routing",
            )

            data_processor_node = workflow._route_to_data_processor(postgres_state)
            print(f"✓ Data Processor routes to: {data_processor_node}")
            assert data_processor_node == "postgres_data_processor", (
                f"Expected postgres_data_processor, got {data_processor_node}"
            )

            materializer_node = workflow._route_to_materializer(postgres_state)
            print(f"✓ Materializer routes to: {materializer_node}")
            assert materializer_node == "postgres_feature_materializer", (
                f"Expected postgres_feature_materializer, got {materializer_node}"
            )

            reporter_node = workflow._route_to_reporter(postgres_state)
            print(f"✓ Reporter routes to: {reporter_node}")
            assert reporter_node == "postgres_reporter", (
                f"Expected postgres_reporter, got {reporter_node}"
            )

            print("\n" + "=" * 60)
            print("✅ PostgreSQL routing tests also passed!")
            print("=" * 60)

            print("\n" + "=" * 60)
            print("SUMMARY")
            print("=" * 60)
            print("✅ Workflow correctly routes to BigQuery agents")
            print("✅ Workflow correctly routes to PostgreSQL agents")
            print("✅ Conditional routing is working as expected")
            print("=" * 60 + "\n")

        except Exception as e:
            print(f"\n❌ Error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            break


if __name__ == "__main__":
    asyncio.run(test_bigquery_routing())
